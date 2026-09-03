# Test suite

Correctness for this port is defined as **byte-exact reproduction of the reference
implementation's output**. The `expected/` directory holds golden output captured from
the C implementation; each Pascal check program prints the same text, and `run-tests.sh`
diffs the two.

## Provenance of `expected/`

Copied verbatim from [`pcg-c` at commit
`83252d9c23df9c82ecb42210afed61a7b42402d7`](https://github.com/imneme/pcg-c/tree/83252d9c23df9c82ecb42210afed61a7b42402d7):

| Here | From |
| --- | --- |
| `expected/high/` (18 files) | `pcg-c/test-high/expected/` |
| `expected/low/` (56 files) | `pcg-c/test-low/expected/` |

These files are checked in rather than referenced through the submodule so the suite keeps
working when submodules are absent, and so a reference-implementation update becomes a
visible diff rather than a silent change in what we test against.

To re-capture after intentionally bumping the `pcg-c` submodule:

```sh
cd subs/pcg-c && make && cd test-high && sh run-tests.sh   # regenerates its own actual/
cp subs/pcg-c/test-high/expected/*.out tests/expected/high/
cp subs/pcg-c/test-low/expected/*.out  tests/expected/low/
```

## Why 74 golden files and not 96

The reference has 96 generator check programs in total (76 low-level, 20 high-level)
but only 74 golden output files. Excluded from the golden set:

- **the 20 low-level `unique` variants**, and
- **`pcg32u` / `pcg64u`**, their high-level aliases — which is why `expected/high/` holds 18
  files for 20 targets.

The `unique` stream style derives its LCG increment from the *address of the state variable*.
That makes it self-seeding, but its output is deliberately not reproducible across runs,
builds, or machines, so it cannot have golden output — in C or in Pascal. Exercise these for
crash-freedom and distribution sanity only; `run-tests.sh` runs them and discards their output.

(`pcg-c/test-low` also contains `check-base.c`, which is the shared driver body rather than a
program, so the directory holds 77 `.c` files for 76 variants.)

## Layout

```
low/        check programs for the low-level API (pcg_setseq_64_xsh_rr_32_random_r, ...)
high/       check programs for the high-level API (pcg32, pcg64, ...)
expected/   golden output, as above
actual/     generated at run time; git-ignored
run-tests.sh
```

## Running

```sh
make test                 # from the repo root: build everything, then diff
sh tests/run-tests.sh     # diff only, against whatever is already built
```

Each check program is also runnable on its own and takes the same arguments as its C
counterpart — `[-r] [rounds]`, where `-r` seeds from system entropy (making output
nondeterministic, so it will not match the golden file) and `rounds` defaults to 5:

```sh
tests/high/check-pcg32          # 5 rounds, fixed seed 42/54 — matches expected/high/check-pcg32.out
tests/high/check-pcg32 -r 10    # 10 rounds, entropy-seeded
```

## Phase 2: DUnitX

Once the golden-diff suite is green, a thin DUnitX/FPCUnit layer will wrap each check program
as a single test case so results show up in IDE and CI test reporting. The golden diff stays
the source of truth; the wrapper only reports it.
