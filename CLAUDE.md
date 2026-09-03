# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project state

An Object Pascal (Delphi + Free Pascal) port of the PCG random number generator family.

**Scaffolding is complete. `PCG.Variants` is done for 8/16/32/64-bit state and verified
against the golden data.** Still to write: `PCG.UInt128` + the 128-bit variants, `PCG.Random`
(the high-level alias layer), `PCG.Global`, `PCG.Entropy`, the shared check-program driver, and
the check programs themselves.

`src/PCG.Variants.pas` is **mechanically generated** by `tools/gen-pcg-variants.py` — edit the
generator, not the unit, and re-run `python3 tools/gen-pcg-variants.py` from the repo root. The
C header was itself produced by preprocessor metaprogramming over the same grid; hand-writing
~2200 lines of near-identical Pascal would just invite transcription errors.

Target dialect: Free Pascal `{$MODE DELPHI}` plus recent Delphi, from one set of sources.
Only FPC is installed here, so Delphi compatibility is maintained by discipline: stick to the
RTL, avoid FPC-only syntax, and keep anything correctness-critical in source directives rather
than in compiler flags or project settings.

## Conventions (decided — do not re-litigate)

- **Unit naming: dotted namespace.** `PCG.Variants.pas` (low-level), `PCG.Random.pas`
  (high-level API), `PCG.UInt128.pas` (emulated 128-bit math), `PCG.Global.pas` (global-state
  API), `PCG.Entropy.pas` (system entropy). Verified: FPC resolves dotted unit names in
  `{$MODE DELPHI}`.
- **Layout is Pascal-idiomatic**, *not* the C-inherited `include/src/test-low/...` split —
  a Pascal unit is both header and implementation, so `include/` would hold nothing.
- **Check programs keep the reference's exact filenames**, hyphens and all
  (`tests/high/check-pcg32.dpr`). Verified: FPC accepts hyphenated `.dpr` names and emits a
  matching binary, so each program maps 1:1 onto `tests/expected/<group>/<name>.out`.
- **Testing is golden-output diff first**, DUnitX wrapper later (phase 2). The diff stays the
  source of truth; the wrapper would only report it.
- **Low-level names map to C by a fixed rule**, documented at the top of `PCG.Variants.pas`:
  `pcg_setseq_64_xsh_rr_32_random_r` → `PCG_SetSeq64_XSH_RR_32_Random`. Keep it mechanical so
  the unit stays diffable against `pcg_variants.h`.

## Commands

```sh
make                      # library units, check programs, samples
make lib                  # library units only — fastest syntax/type check
make test                 # build, then diff against tests/expected/
make strict               # rebuild with warnings as errors (before committing)
make clean
make help

sh tests/run-tests.sh     # diff only, against whatever is already built
sh tests/run-tests.sh -v  # ...and list every variant not yet ported

tests/high/check-pcg32           # one program; 5 rounds, fixed seed, matches golden
tests/high/check-pcg32 -r 10     # 10 rounds, entropy-seeded (will NOT match golden)
```

The runner reports matched / mismatched / not-built separately and only fails on mismatch, so
it is usable from the first day of the port. Diffs land in `tests/actual/<group>/<name>.diff`.

```sh
make verify                          # check PCG.Variants against the golden data
python3 tools/gen-pcg-variants.py    # regenerate src/PCG.Variants.pas
```

`make verify` exists because `make test` currently reports 74 not-built and therefore proves
nothing. It generates a program from the golden `.out` files and checks every non-128-bit
low-level variant four ways — raw values, `Advance(-n)` round-trip, 65 coins, 33 dice — for 160
assertions. Retire it once the check programs land.

Reference implementations, for regenerating or cross-checking:

```sh
cd pcg-c && make test        # builds libpcg_random.a + both suites, diffs its own expected/
cd pcg-cpp && make test      # header-only; nothing to install
```

## Reference material (submodules — read-only)

| Path | Use it for |
| --- | --- |
| `pcg-c/` | **Primary porting source.** `include/pcg_variants.h` (2544 lines) is the entire library; `src/*.c` are out-of-line copies plus the `_advance_r` functions. |
| `pcg-cpp/` | `include/pcg_uint128.hpp` — the `uint_x4` emulated-128-bit class, the model for `PCG.UInt128`. Also the extended (k-dimensionally equidistributed) generators, which `pcg-c` lacks. |
| `NIST-Statistical-Test-Suite/` | Empirical randomness validation. `./setup.sh` once, then `cd sts && make`; `./assess` is interactive. Results in `sts/experiments/AlgorithmTesting/finalAnalysisReport.txt`. Its `Universal` test legitimately fails on short inputs — check input length before blaming the generator. |
| `docs/` | O'Neill's PCG paper (HMC-CS-2014-0905). `PCG_Family-PRNG-hmc-cs-2014-0905.md` is a text conversion — grep that rather than the PDF when chasing a derivation or constant. |

`git submodule update --init --recursive` if empty.

## The PCG naming taxonomy

This is the organizing principle of `pcg_variants.h` and should be the organizing principle of
the Pascal units too. Every low-level generator name decomposes as:

```
pcg_<stream-style>_<state-bits>_<output-func>_<output-bits>_<operation>_r
     ^oneseq/setseq/  ^8/16/32/    ^xsh_rs      ^8..128       ^random/boundedrand/
      mcg/unique       64/128       xsh_rr                     srandom/advance/step
                                    rxs_m_xs
                                    rxs_m
                                    xsl_rr        (>= 64-bit only)
                                    xsl_rr_rr     (>= 64-bit only)
```

**Stream styles** determine the LCG increment and therefore the state record:
- `oneseq` — fixed increment; state is just `state`.
- `setseq` — caller-selected stream; state is `state` + `inc` (`inc` always forced odd).
- `mcg` — pure multiplicative, increment 0; period is 2^bits/4, low bits are weak.
- `unique` — increment from the *address of the state variable* (`((intptr_t)rng) | 1`).
  In Pascal use `NativeUInt(@Self) or 1`. Inherently non-reproducible, hence no golden output.

**Output functions** (`pcg_output_*`, `pcg_variants.h` lines ~116–290) are pure state→output
permutations. Port these first and in isolation — everything else composes them.

**The high-level API is a pure alias layer** (`pcg_variants.h` lines ~2372–2500, `typedef` +
`#define` only):

- `pcg32` → `pcg_setseq_64_xsh_rr_32` — the default; 2^64 period × 2^63 streams
- `pcg32s`/`pcg32u`/`pcg32f` → the `oneseq`/`unique`/`mcg` flavors (`pcg32f` is `xsh_rs`)
- `pcg64` → `pcg_setseq_128_xsl_rr_64`
- `…i` suffix → `rxs_m_xs`, full-state variants with invertible output ("insecure")
- `…si` suffix → the `oneseq` flavor of those

In Pascal this alias layer is where records-with-methods belong. Keep the low-level
implementations as plain routines over state records so the mapping back to `pcg_variants.h`
stays one-to-one and auditable.

Also a **global-state API** (`pcg-global-32.c`, `pcg-global-64.c`): thin wrappers over one
file-static instance.

## Porting hazards specific to Object Pascal

Each of these was verified on FPC 3.2.3 in this repo, not assumed.

- **Constant folding overflows at compile time, and no flag disables it.**
  `UInt64(6364136223846793005) * 42 + 54` is rejected outright — *"Error: Overflow in
  arithmetic operation"* — even under `-Co-`, because both operands are constants. Declare the
  multiplier/increment as typed constants and apply them to a **runtime variable**. This will
  bite when writing the static-initializer values from `PCG_STATE_*_INITIALIZER`.
- **Overflow/range checks must be off, and source directives are the guarantee.**
  With `-Co+` the LCG step dies with RTE 215. `{$Q-}{$R-}` in the unit **overrides** the
  command line (verified), so put it in every library unit — a Delphi project with checks
  enabled must still produce correct code. The `Makefile` also passes `-Co- -Cr-` as a backstop.
- **No native 128-bit integer.** Nothing equivalent to `__uint128_t` exists, so every
  `pcg64*`/`pcg128*` variant needs emulated multiply, add, shift, rotate, and `mod` (for
  `boundedrand`). Port `pcg_uint128.hpp`'s `uint_x4` rather than inventing one. Expect this to
  be the largest single chunk of work — **do the 8/16/32-bit and `pcg32` families first.**
  The runner's per-variant reporting makes that incremental path natural.
- **Unsigned semantics.** `UInt64 shr n` is a logical shift in Delphi mode (verified), but
  mixing signed and unsigned in one expression silently promotes. Keep every intermediate
  explicitly `UInt8/UInt16/UInt32/UInt64`.
- **Rotates.** `pcg_rotr_*` is `(value shr rot) or (value shl ((-rot) and mask))`. No portable
  built-in; write it explicitly and mask the shift count.
- **`advance` / jump-ahead** (`src/pcg-advance-*.c`) is the O(log n) LCG-power algorithm, and
  serves jump-*back* via unsigned wraparound of `delta`. The check programs exercise this with
  `Advance(-NumValues)`, so a negative delta as an unsigned value must round-trip exactly.
- **`boundedrand` bias rejection** uses `threshold = (-bound) mod bound` on the unsigned type.
  Reproduce the arithmetic exactly or the golden coin/dice/card sequences diverge.

## How the tests work

`tests/expected/` holds 74 golden `.out` files copied from `pcg-c` at commit
`83252d973...` (see `tests/README.md` for provenance and for why 22 of the 96 variants have
none). They are checked in rather than read through the submodule, so the suite works without
submodules and a reference bump shows up as a visible diff.

There is no preprocessor in Pascal, so the C `#define XX_RANDOM(...)` + `#include "check-base.c"`
pattern does not translate. Use a shared driver unit that takes the per-variant operations as
callbacks plus formatting metadata (label, values per round, hex width); each `check-*.dpr` is
then a thin program that fills in that record. Outputs of different widths need either separate
driver entry points or normalization to `UInt64` / the 128-bit record.

One check program covers a lot at once — per round it prints raw values, the same values again
after `Advance(-n)`, 65 coin flips, 33 dice rolls, and a shuffled 52-card deal — so a single
diff catches errors in the output function, the advance path, and bounded generation together.
