#!/usr/bin/env python3
"""Generate src/PCG.Variants.pas -- the low-level PCG API for 8/16/32/64-bit state.

The C reference (pcg-c/include/pcg_variants.h) was itself produced by
C-preprocessor metaprogramming over a regular grid of
{stream style} x {state size} x {output function}.  Pascal has no equivalent,
and hand-writing ~1500 lines of near-identical code invites transcription
errors, so we generate it the same way.

Run from the repository root:  python3 tools/gen-pcg-variants.py

128-bit state is deliberately out of scope here; it needs the emulated
128-bit type in PCG.UInt128 and will be generated into its own unit.
"""

import sys

OUT = 'src/PCG.Variants.pas'
SIZES = [8, 16, 32, 64]
STYLES = ['OneSeq', 'SetSeq', 'MCG', 'Unique']

# ---------------------------------------------------------------------------
# Constants, transcribed from pcg_variants.h
# ---------------------------------------------------------------------------

MULT = {8: '141', 16: '12829', 32: '747796405', 64: 'UInt64($5851F42D4C957F2D)'}
INCR = {8: '77',  16: '47989', 32: '2891336453', 64: 'UInt64($14057B7EF767814F)'}

INIT_ONESEQ = {8: '$D7', 16: '$20DF', 32: '$46B56677', 64: 'UInt64($4D595DF4D0F33173)'}
INIT_MCG    = {8: '$E5', 16: '$A5E5', 32: '$D15EA5E5', 64: 'UInt64($CAFEF00DD15EA5E5)'}
INIT_SETSEQ = {
    8:  ('$9B', '$DB'),
    16: ('$E39B', '$5BDB'),
    32: ('$EC02D89B', '$94B95BDB'),
    64: ('UInt64($853C49E6748FEA9B)', 'UInt64($DA3E39CB94B95BDB)'),
}

# ---------------------------------------------------------------------------
# Output functions.  'local' is a list of (name, type); 'body' is Pascal.
#
# Where C relies on assignment to a narrower type to truncate, we declare the
# local at exactly that width and rely on the same truncation ({$Q-}{$R-}).
# Note RXS_M_16_8 keeps 32 bits before shifting (uint16 promotes to int in C)
# while RXS_M_XS_16_16 truncates to 16 first -- they are not the same shape.
# ---------------------------------------------------------------------------

OUTPUTS = {
    ('XSH_RS', 16): (8, [], [
        'Result := UInt8(((AState shr 7) xor AState) shr ((AState shr 14) + 3));']),
    ('XSH_RS', 32): (16, [], [
        'Result := UInt16(((AState shr 11) xor AState) shr ((AState shr 30) + 11));']),
    ('XSH_RS', 64): (32, [], [
        'Result := UInt32(((AState shr 22) xor AState) shr ((AState shr 61) + 22));']),

    ('XSH_RR', 16): (8, [], [
        'Result := PCG_RotR8(UInt8(((AState shr 5) xor AState) shr 5), UInt32(AState shr 13));']),
    ('XSH_RR', 32): (16, [], [
        'Result := PCG_RotR16(UInt16(((AState shr 10) xor AState) shr 12), UInt32(AState shr 28));']),
    ('XSH_RR', 64): (32, [], [
        'Result := PCG_RotR32(UInt32(((AState shr 18) xor AState) shr 27), UInt32(AState shr 59));']),

    ('RXS_M_XS', 8): (8, [('W', 'UInt8')], [
        'W := UInt8(UInt32((AState shr ((AState shr 6) + 2)) xor AState) * 217);',
        'Result := UInt8((W shr 6) xor W);']),
    ('RXS_M_XS', 16): (16, [('W', 'UInt16')], [
        'W := UInt16(UInt32((AState shr ((AState shr 13) + 3)) xor AState) * 62169);',
        'Result := UInt16((W shr 11) xor W);']),
    ('RXS_M_XS', 32): (32, [('W', 'UInt32')], [
        'W := UInt32((AState shr ((AState shr 28) + 4)) xor AState) * 277803737;',
        'Result := (W shr 22) xor W;']),
    ('RXS_M_XS', 64): (64, [('W', 'UInt64')], [
        'W := ((AState shr ((AState shr 59) + 5)) xor AState) * UInt64($AEF17502108EF2D9);',
        'Result := (W shr 43) xor W;']),

    ('RXS_M', 16): (8, [('W', 'UInt32')], [
        'W := UInt32((AState shr ((AState shr 13) + 3)) xor AState) * 62169;',
        'Result := UInt8(W shr 8);']),
    ('RXS_M', 32): (16, [('W', 'UInt32')], [
        'W := UInt32((AState shr ((AState shr 28) + 4)) xor AState) * 277803737;',
        'Result := UInt16(W shr 16);']),
    ('RXS_M', 64): (32, [('W', 'UInt64')], [
        'W := ((AState shr ((AState shr 59) + 5)) xor AState) * UInt64($AEF17502108EF2D9);',
        'Result := UInt32(W shr 32);']),

    ('XSL_RR', 64): (32, [], [
        'Result := PCG_RotR32(UInt32(AState shr 32) xor UInt32(AState), UInt32(AState shr 59));']),

    ('XSL_RR_RR', 64): (64,
        [('Rot1', 'UInt32'), ('High32', 'UInt32'), ('Low32', 'UInt32'),
         ('Xored', 'UInt32'), ('NewLow', 'UInt32'), ('NewHigh', 'UInt32')], [
        'Rot1 := UInt32(AState shr 59);',
        'High32 := UInt32(AState shr 32);',
        'Low32 := UInt32(AState);',
        'Xored := High32 xor Low32;',
        'NewLow := PCG_RotR32(Xored, Rot1);',
        'NewHigh := PCG_RotR32(High32, NewLow and 31);',
        'Result := (UInt64(NewHigh) shl 32) or NewLow;']),
}

# Output function order per state size, matching pcg_variants.h.
ORDER = {
    8:  [('RXS_M_XS', 8)],
    16: [('XSH_RS', 8), ('XSH_RR', 8), ('RXS_M_XS', 16), ('RXS_M', 8)],
    32: [('XSH_RS', 16), ('XSH_RR', 16), ('RXS_M_XS', 32), ('RXS_M', 16)],
    64: [('XSH_RS', 32), ('XSH_RR', 32), ('RXS_M_XS', 64), ('RXS_M', 32),
         ('XSL_RR', 32), ('XSL_RR_RR', 64)],
}


def u(bits):
    return 'UInt%d' % bits


def rec(style, bits):
    return 'TPCGStateSetSeq%d' % bits if style == 'SetSeq' else 'TPCGState%d' % bits


def variants(style, bits):
    """Which (output func, out bits) pairs exist for this style and state size.

    Mirrors pcg_variants.h exactly:
      - MCG has no 8-bit form, and omits outputs as wide as the state
        (the low bits of an MCG are weak, so using the whole state is unsound).
      - Unique has no 8-bit form.
    """
    if bits == 8 and style in ('MCG', 'Unique'):
        return []
    out = []
    for func, obits in ORDER[bits]:
        if style == 'MCG' and obits == bits:
            continue
        out.append((func, obits))
    return out


def gen_random_name(style, bits, func, obits):
    return 'PCG_%s%d_%s_%d' % (style, bits, func, obits)


# ---------------------------------------------------------------------------

def build():
    I = []   # interface
    M = []   # implementation

    def both(sig):
        I.append(sig + ';')
        return sig

    # ---- types -----------------------------------------------------------
    I.append('type')
    I.append('  { State for the oneseq, mcg and unique styles: the increment is')
    I.append('    implied by the style rather than stored. }')
    for b in SIZES:
        I.append('  TPCGState%d = record' % b)
        I.append('    State: %s;' % u(b))
        I.append('  end;')
        I.append('')
    I.append('  { State for the setseq style, which carries a caller-chosen stream.')
    I.append('    Increment is `inc` in the C reference; it is always odd. }')
    for b in SIZES:
        I.append('  TPCGStateSetSeq%d = record' % b)
        I.append('    State: %s;' % u(b))
        I.append('    Increment: %s;' % u(b))
        I.append('  end;')
        I.append('')

    # ---- constants -------------------------------------------------------
    I.append('const')
    I.append('  { LCG parameters. }')
    for b in SIZES:
        I.append('  PCG_DEFAULT_MULTIPLIER_%d = %s;' % (b, MULT[b]))
    I.append('')
    for b in SIZES:
        I.append('  PCG_DEFAULT_INCREMENT_%d = %s;' % (b, INCR[b]))
    I.append('')
    I.append('  { Static initializers, for when calling SRandom is inconvenient. }')
    I.append('const')
    for b in SIZES:
        I.append('  PCG_STATE_ONESEQ_%d_INITIALIZER: TPCGState%d = (State: %s);'
                 % (b, b, INIT_ONESEQ[b]))
    I.append('')
    for b in SIZES:
        I.append('  PCG_STATE_UNIQUE_%d_INITIALIZER: TPCGState%d = (State: %s);'
                 % (b, b, INIT_ONESEQ[b]))
    I.append('')
    for b in SIZES:
        I.append('  PCG_STATE_MCG_%d_INITIALIZER: TPCGState%d = (State: %s);'
                 % (b, b, INIT_MCG[b]))
    I.append('')
    for b in SIZES:
        st, inc = INIT_SETSEQ[b]
        I.append('  PCG_STATE_SETSEQ_%d_INITIALIZER: TPCGStateSetSeq%d = '
                 '(State: %s; Increment: %s);' % (b, b, st, inc))
    I.append('')

    # ---- rotates ---------------------------------------------------------
    I.append('{ Rotate helpers.  ARot is always < the width, so (Bits - ARot) and Mask')
    I.append('  is a safe spelling of C\'s ((-rot) & mask). }')
    for b in SIZES:
        both('function PCG_RotR%d(AValue: %s; ARot: UInt32): %s' % (b, u(b), u(b)))
        M.append('function PCG_RotR%d(AValue: %s; ARot: UInt32): %s;' % (b, u(b), u(b)))
        M.append('begin')
        M.append('  Result := %s((AValue shr ARot) or (AValue shl ((%d - ARot) and %d)));'
                 % (u(b), b, b - 1))
        M.append('end;')
        M.append('')
    I.append('')

    # ---- output functions -------------------------------------------------
    I.append('{ Output functions -- the permutations that make PCG what it is.')
    I.append('  Each is a pure function of the state; everything else composes these. }')
    for b in SIZES:
        for func, obits in ORDER[b]:
            _, locals_, body = OUTPUTS[(func, b)]
            sig = 'function PCG_Output_%s_%d_%d(AState: %s): %s' % (
                func, b, obits, u(b), u(obits))
            both(sig)
            M.append(sig + ';')
            if locals_:
                M.append('var')
                for n, t in locals_:
                    M.append('  %s: %s;' % (n, t))
            M.append('begin')
            for line in body:
                M.append('  ' + line)
            M.append('end;')
            M.append('')
    I.append('')

    # ---- advance (jump-ahead) --------------------------------------------
    I.append('{ Multi-step advance: state after ADelta steps, in O(log ADelta).')
    I.append('  ADelta is unsigned, so passing a wrapped negative value jumps back. }')
    for b in SIZES:
        sig = ('function PCG_AdvanceLCG%d(AState, ADelta, ACurMult, ACurPlus: %s): %s'
               % (b, u(b), u(b)))
        both(sig)
        M.append(sig + ';')
        M.append('var')
        M.append('  AccMult, AccPlus: %s;' % u(b))
        M.append('begin')
        M.append('  AccMult := 1;')
        M.append('  AccPlus := 0;')
        M.append('  while ADelta > 0 do')
        M.append('  begin')
        M.append('    if (ADelta and 1) <> 0 then')
        M.append('    begin')
        M.append('      AccMult := %s(AccMult * ACurMult);' % u(b))
        M.append('      AccPlus := %s(AccPlus * ACurMult + ACurPlus);' % u(b))
        M.append('    end;')
        M.append('    ACurPlus := %s((ACurMult + 1) * ACurPlus);' % u(b))
        M.append('    ACurMult := %s(ACurMult * ACurMult);' % u(b))
        M.append('    ADelta := ADelta shr 1;')
        M.append('  end;')
        M.append('  Result := %s(AccMult * AState + AccPlus);' % u(b))
        M.append('end;')
        M.append('')
    I.append('')

    # ---- step / advance / srandom per style ------------------------------
    I.append('{ Step, advance and seed, one set per style and size.  Step and Advance')
    I.append('  are semi-private: there is rarely a reason to call them directly. }')
    for style in STYLES:
        for b in SIZES:
            R = rec(style, b)
            # the increment expression for this style
            if style == 'OneSeq':
                plus = 'PCG_DEFAULT_INCREMENT_%d' % b
            elif style == 'SetSeq':
                plus = 'ARng.Increment'
            elif style == 'MCG':
                plus = '0'
            else:  # Unique -- increment comes from the state's own address
                plus = '%s(NativeUInt(@ARng) or 1)' % u(b)

            sig = 'procedure PCG_%s%d_Step(var ARng: %s)' % (style, b, R)
            both(sig)
            M.append(sig + ';')
            M.append('begin')
            if style == 'MCG':
                M.append('  ARng.State := %s(ARng.State * PCG_DEFAULT_MULTIPLIER_%d);'
                         % (u(b), b))
            else:
                M.append('  ARng.State := %s(ARng.State * PCG_DEFAULT_MULTIPLIER_%d + %s);'
                         % (u(b), b, plus))
            M.append('end;')
            M.append('')

            sig = ('procedure PCG_%s%d_Advance(var ARng: %s; ADelta: %s)'
                   % (style, b, R, u(b)))
            both(sig)
            M.append(sig + ';')
            M.append('begin')
            M.append('  ARng.State := PCG_AdvanceLCG%d(ARng.State, ADelta,' % b)
            M.append('    PCG_DEFAULT_MULTIPLIER_%d, %s);' % (b, plus))
            M.append('end;')
            M.append('')

            if style == 'SetSeq':
                sig = ('procedure PCG_%s%d_SRandom(var ARng: %s; AInitState, AInitSeq: %s)'
                       % (style, b, R, u(b)))
                both(sig)
                M.append(sig + ';')
                M.append('begin')
                M.append('  ARng.State := 0;')
                M.append('  ARng.Increment := %s((AInitSeq shl 1) or 1);' % u(b))
                M.append('  PCG_%s%d_Step(ARng);' % (style, b))
                M.append('  ARng.State := %s(ARng.State + AInitState);' % u(b))
                M.append('  PCG_%s%d_Step(ARng);' % (style, b))
                M.append('end;')
            elif style == 'MCG':
                sig = ('procedure PCG_%s%d_SRandom(var ARng: %s; AInitState: %s)'
                       % (style, b, R, u(b)))
                both(sig)
                M.append(sig + ';')
                M.append('begin')
                M.append('  ARng.State := AInitState or 1;')
                M.append('end;')
            else:
                sig = ('procedure PCG_%s%d_SRandom(var ARng: %s; AInitState: %s)'
                       % (style, b, R, u(b)))
                both(sig)
                M.append(sig + ';')
                M.append('begin')
                M.append('  ARng.State := 0;')
                M.append('  PCG_%s%d_Step(ARng);' % (style, b))
                M.append('  ARng.State := %s(ARng.State + AInitState);' % u(b))
                M.append('  PCG_%s%d_Step(ARng);' % (style, b))
                M.append('end;')
            M.append('')
        I.append('')

    # ---- generation ------------------------------------------------------
    I.append('{ Generation.  Random returns the full range of its type; BoundedRand')
    I.append('  returns [0, ABound) without modulo bias, by rejecting outputs below')
    I.append('  a threshold that makes the range an exact multiple of ABound. }')
    for style in STYLES:
        for b in SIZES:
            R = rec(style, b)
            for func, obits in variants(style, b):
                base = gen_random_name(style, b, func, obits)
                ot = u(obits)

                sig = 'function %s_Random(var ARng: %s): %s' % (base, R, ot)
                both(sig)
                M.append(sig + ';')
                M.append('var')
                M.append('  OldState: %s;' % u(b))
                M.append('begin')
                M.append('  OldState := ARng.State;')
                M.append('  PCG_%s%d_Step(ARng);' % (style, b))
                M.append('  Result := PCG_Output_%s_%d_%d(OldState);' % (func, b, obits))
                M.append('end;')
                M.append('')

                sig = ('function %s_BoundedRand(var ARng: %s; ABound: %s): %s'
                       % (base, R, ot, ot))
                both(sig)
                M.append(sig + ';')
                M.append('var')
                M.append('  Threshold, R: %s;' % ot)
                M.append('begin')
                M.append('  Result := 0;')
                M.append('  Threshold := %s(-ABound) mod ABound;' % ot)
                M.append('  while True do')
                M.append('  begin')
                M.append('    R := %s_Random(ARng);' % base)
                M.append('    if R >= Threshold then')
                M.append('    begin')
                M.append('      Result := R mod ABound;')
                M.append('      Break;')
                M.append('    end;')
                M.append('  end;')
                M.append('end;')
                M.append('')
            I.append('')

    return I, M


HEADER = """unit PCG.Variants;

{
  PCG Random Number Generation, Object Pascal Edition.

  Original C/C++ implementation Copyright 2014-2019 Melissa O'Neill,
  and the PCG Project contributors.

  Object Pascal edition by Jim McKeeth.
  https://github.com/jimmckeeth/pcg-pascal

  SPDX-License-Identifier: (Apache-2.0 OR MIT)

  For additional information about the PCG random number generation scheme,
  visit https://www.pcg-random.org/.

  ---------------------------------------------------------------------------

  MECHANICALLY GENERATED by tools/gen-pcg-variants.py -- edit that, not this.

  This is the low-level API, where names spell out the exact generator.  Most
  code should use PCG.Random instead.  Names map onto the C reference
  (pcg-c/include/pcg_variants.h) by a fixed rule:

      pcg_setseq_64_xsh_rr_32_random_r  ->  PCG_SetSeq64_XSH_RR_32_Random
      pcg_oneseq_16_step_r              ->  PCG_OneSeq16_Step
      pcg_output_xsl_rr_64_32           ->  PCG_Output_XSL_RR_64_32
      pcg_advance_lcg_32                ->  PCG_AdvanceLCG32

  and a generator name decomposes as
  PCG_<style><state bits>_<output function>_<output bits>:

      style         OneSeq  fixed increment
                    SetSeq  caller-chosen stream, increment stored in the state
                    MCG     no increment; shorter period, weak low bits
                    Unique  increment from the state variable's own address,
                            so the sequence is NOT reproducible across runs
      output func   XSH_RS  XSH_RR  RXS_M_XS  RXS_M  XSL_RR  XSL_RR_RR

  MCG has no 8-bit form and no output as wide as its state; Unique has no
  8-bit form.  128-bit state lives in a separate unit -- Delphi and FPC have
  no native 128-bit integer, so it needs the emulated type in PCG.UInt128.

  IMPORTANT: the $Q- and $R- directives below are load-bearing.  The LCG step
  depends on silent
  integer wraparound; with overflow checking on it raises at runtime.  They are
  set here rather than left to project settings, so a Delphi project with checks
  enabled still produces correct results.
}

{$MODE DELPHI}
{$H+}
{$J-}
{$Q-}
{$R-}

interface

"""


def main():
    I, M = build()
    text = HEADER + '\n'.join(I) + '\nimplementation\n\n' + '\n'.join(M) + 'end.\n'
    with open(OUT, 'w') as f:
        f.write(text)
    nfn = sum(1 for line in I if line.startswith(('function ', 'procedure ')))
    print('wrote %s: %d lines, %d routines' % (OUT, text.count('\n') + 1, nfn))


if __name__ == '__main__':
    sys.exit(main())
