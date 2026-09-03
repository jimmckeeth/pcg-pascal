#!/usr/bin/env python3
"""Verify src/PCG.Variants.pas against the golden data in tests/expected/low/.

This is an interim check for the period before the check programs exist.  It
reads each golden .out file, pulls the seed constants out of the corresponding
C source, generates a Pascal program that reproduces Round 1 through the
low-level API, compiles it and diffs the result.

For every non-128-bit low-level variant it checks four things:

    values    the raw generator output           -> the output function
    Advance   the same values after Advance(-n)  -> the jump-ahead path
    Coins     65 x BoundedRand(2)                -> bounded generation
    Rolls     33 x BoundedRand(6)                -> bounded generation

Run from the repository root:  python3 tools/verify-variants.py

Once tests/low/ and tests/high/ hold real check programs, `make test` covers
all of this and more (it also diffs the card shuffle and every later round),
and this script can go away.
"""

import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

STYLE = {'oneseq': 'OneSeq', 'setseq': 'SetSeq', 'mcg': 'MCG', 'unique': 'Unique'}


def collect():
    """Build the per-variant check data from the golden files."""
    checks, decls, skipped = [], {}, []

    for path in sorted(glob.glob('tests/expected/low/*.out')):
        name = os.path.basename(path)[:-4]           # check-setseq-64-xsl-rr-rr-64
        parts = name.split('-')[1:]
        style, bits, obits = parts[0], int(parts[1]), int(parts[-1])
        func = '_'.join(parts[2:-1]).upper()

        if bits == 128 or obits == 128:
            skipped.append(name)                      # needs PCG.UInt128
            continue

        csrc = 'pcg-c/test-low/%s.c' % name
        if not os.path.exists(csrc):
            skipped.append(name)                      # submodule not checked out
            continue
        src = open(csrc).read()
        seeds = re.search(r'#define\s+XX_SRANDOM_SEEDCONSTS\s+(.+)', src).group(1)
        seeds = [s.strip().rstrip('u') for s in seeds.strip().split(',')]
        nvals = int(re.search(r'#define\s+XX_NUMVALUES\s+(\d+)', src).group(1))

        lines = open(path).read().split('\n')
        i = lines.index('Round 1:') + 1
        vals = []
        while i < len(lines) and not lines[i].startswith('  Again:'):
            vals += re.findall(r'0x[0-9a-f]+', lines[i])
            i += 1
        if len(vals) != nvals:
            raise SystemExit('%s: parsed %d values, expected %d'
                             % (name, len(vals), nvals))

        blk = '\n'.join(lines[i:i + 8])
        coins = re.search(r'  Coins: ([HT]+)', blk).group(1)
        rolls = re.search(r'  Rolls:((?: \d+)+)', blk).group(1).strip()

        ps = STYLE[style]
        var = 'V%s%d' % (ps, bits)
        decls[var] = ('TPCGStateSetSeq%d' % bits if style == 'setseq'
                      else 'TPCGState%d' % bits)
        checks.append(dict(
            name=name, var=var, nvals=nvals, digits=obits // 4,
            srandom='PCG_%s%d_SRandom(%s, %s)' % (ps, bits, var, ', '.join(seeds)),
            random='PCG_%s%d_%s_%d_Random' % (ps, bits, func, obits),
            bounded='PCG_%s%d_%s_%d_BoundedRand' % (ps, bits, func, obits),
            advance='PCG_%s%d_Advance(%s, UInt%d(-%d))' % (ps, bits, var, bits, nvals),
            values=' '.join(vals), coins=coins, rolls=rolls))

    return checks, decls, skipped


PROGRAM = '''program verifyvariants;
{$MODE DELPHI}{$H+}{$Q-}{$R-}
uses SysUtils, PCG.Variants;
var
  Failures: Integer = 0;
  Passes: Integer = 0;

procedure Check(const AName, AGot, AExpected: string);
begin
  if AGot = AExpected then
    Inc(Passes)
  else
  begin
    WriteLn('  FAIL  ', AName);
    WriteLn('          got: ', AGot);
    WriteLn('          exp: ', AExpected);
    Inc(Failures);
  end;
end;

function H(AValue: UInt64; ADigits: Integer): string;
begin
  Result := '0x' + LowerCase(IntToHex(AValue, ADigits));
end;

var
%(decls)s
  S, S2: string;
  i: Integer;
begin
%(body)s
  WriteLn(Passes, ' passed, ', Failures, ' failed.');
  Halt(Ord(Failures <> 0));
end.
'''


def emit(checks, decls):
    body = []
    for c in checks:
        body += [
            '  %(srandom)s;' % c,
            "  S := '';",
            '  for i := 1 to %(nvals)d do S := S + H(%(random)s(%(var)s), %(digits)d)'
            " + ' ';" % c,
            "  Check('%(name)s', Trim(S), '%(values)s');" % c,
            '  %(advance)s;' % c,
            "  S2 := '';",
            '  for i := 1 to %(nvals)d do S2 := S2 + H(%(random)s(%(var)s), %(digits)d)'
            " + ' ';" % c,
            "  Check('%(name)s [Advance]', Trim(S2), Trim(S));" % c,
            "  S := '';",
            '  for i := 1 to 65 do if %(bounded)s(%(var)s, 2) <> 0'
            " then S := S + 'H' else S := S + 'T';" % c,
            "  Check('%(name)s [Coins]', S, '%(coins)s');" % c,
            "  S := '';",
            '  for i := 1 to 33 do S := S + IntToStr(%(bounded)s(%(var)s, 6) + 1)'
            " + ' ';" % c,
            "  Check('%(name)s [Rolls]', Trim(S), '%(rolls)s');" % c,
            '',
        ]
    return PROGRAM % dict(
        decls='\n'.join('  %s: %s;' % (v, t) for v, t in sorted(decls.items())),
        body='\n'.join(body))


def main():
    if not os.path.exists('src/PCG.Variants.pas'):
        raise SystemExit('run from the repository root')

    checks, decls, skipped = collect()
    print('%d variants to check (%d skipped: 128-bit or submodule absent)'
          % (len(checks), len(skipped)))

    tmp = tempfile.mkdtemp(prefix='pcg-verify-')
    try:
        prog = os.path.join(tmp, 'verifyvariants.dpr')
        with open(prog, 'w') as f:
            f.write(emit(checks, decls))

        units = os.path.join(tmp, 'units')
        os.makedirs(units)
        build = subprocess.run(
            [os.environ.get('FPC', 'fpc'), '-Mdelphi', '-O2', '-Co-', '-Cr-',
             '-Fusrc', '-FU' + units, '-FE' + tmp, '-vew', prog],
            capture_output=True, text=True)
        if build.returncode != 0:
            print(build.stdout, build.stderr)
            return 1

        run = subprocess.run([os.path.join(tmp, 'verifyvariants')],
                             capture_output=True, text=True)
        sys.stdout.write(run.stdout)
        sys.stderr.write(run.stderr)
        return run.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
