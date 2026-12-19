# PCG RNG — Object Pascal Edition

Related projects: [DelphiCSPRNG](https://github.com/jimmckeeth/DelphiCSPRNG) | [prng-pascal](https://github.com/jimmckeeth/prng-pascal)

[PCG-Random website]: https://pcg-random.org "A Family of Better Random Number Generators"

An Object Pascal implementation of the PCG family of random number generators —
fast, statistically excellent, and with useful features that most generators lack
(selectable streams, cheap jump-ahead, small state).

Full details of the algorithms are at the [PCG-Random website] and in
`docs/`, which contains O'Neill's original paper.

Written for Free Pascal `{$MODE DELPHI}` and recent versions of Delphi from a
single set of sources, and ported from the reference
[C](https://github.com/imneme/pcg-c) and
[C++](https://github.com/imneme/pcg-cpp) implementations.

## Status

**Port in progress.** The repository currently holds the reference
implementations, the golden test data migrated from them, and the build and test
harness. The Pascal sources in `src/` are being written against that harness.

Correctness here means *byte-exact agreement with the reference C
implementation* — see [Testing](#testing).

## Requirements

- **Free Pascal** 3.2.0 or newer, or
- **Delphi** 10.4 or newer (earlier versions likely work; untested)

The core library depends only on the RTL. Reading system entropy (`PCG.Entropy`)
is platform-specific but optional — every generator can be seeded with constants.

## Building

```sh
make            # library units, check programs, and samples
make lib        # library units only
make help       # all targets
```

Under Delphi, open the project group and build; there is nothing to configure.

Two settings are load-bearing and are therefore pinned in the sources with
`{$Q-}{$R-}` rather than left to project configuration: the LCG step depends on
**silent integer wraparound**, and enabling overflow or range checks makes it
raise at runtime instead.

## Testing

The reference implementations ship golden output — 74 files covering every
deterministic variant — and this port must reproduce it byte for byte. Each check
program prints exactly what its C counterpart prints, and the runner diffs the two.

```sh
make test                   # build, then diff everything
sh tests/run-tests.sh        # diff only, against what is already built
sh tests/run-tests.sh -v     # ...and list variants not yet ported
```

A single check program exercises the output function, jump-ahead, and bounded
generation at once: per round it prints raw values, the *same* values again after
`Advance(-n)`, 65 coin flips, 33 dice rolls, and a shuffled 52-card deal. Any
arithmetic error anywhere shows up as a diff.

See [`tests/README.md`](tests/README.md) for the provenance of the golden data and
why 22 of the 96 variants deliberately have none.

Statistical validation is separate and uses the bundled NIST suite; see
`NIST-Statistical-Test-Suite/README.md`.

## The two APIs

As in the C edition there is a **low-level API**, where names spell out the exact
generator, and a **high-level API** of short aliases onto it. Prefer the
high-level one.

Low-level names decompose as
`pcg_<stream-style>_<state-bits>_<output-func>_<output-bits>`:

| Part | Values | Meaning |
| --- | --- | --- |
| stream style | `oneseq`, `setseq`, `mcg`, `unique` | how the LCG increment is chosen |
| state bits | 8, 16, 32, 64, 128 | size of internal state |
| output func | `xsh_rs`, `xsh_rr`, `rxs_m_xs`, `rxs_m`, `xsl_rr`, `xsl_rr_rr` | the state→output permutation |
| output bits | 8 … 128 | size of the result |

The high-level aliases are the ones to reach for:

| Alias | Is | Notes |
| --- | --- | --- |
| `pcg32` | `setseq_64_xsh_rr_32` | **the default choice**; 2^64 period × 2^63 streams |
| `pcg64` | `setseq_128_xsl_rr_64` | 64-bit output; needs emulated 128-bit math |
| `pcg32s` / `pcg64s` | `oneseq_…` | single fixed stream, smaller state |
| `pcg32f` / `pcg64f` | `mcg_…` | fastest, shorter period, weak low bits |
| `pcg32u` / `pcg64u` | `unique_…` | increment from the state's own address |
| `pcg32i` / `pcg32si` etc. | `…rxs_m_xs…` | full-size, invertible output — *not* hard to predict |

There is also a global-state API (`PCG.Global`) mirroring `srandom`/`random`, for
when threading a state variable through the program is not worth it.

`unique` generators seed their increment from the address of the state variable.
That makes them self-seeding, but their output is **not reproducible** across
runs, builds, or machines, so they have no golden output and cannot be used where
a sequence must be repeatable.

## Directory structure

```
src/          library units (PCG.Variants, PCG.Random, PCG.UInt128, ...)
tests/
  low/        check programs for the low-level API
  high/       check programs for the high-level API
  expected/   golden output migrated from the C implementation
  run-tests.sh
samples/      readable demo programs
docs/         the PCG paper
subs/pcg-c/        reference C implementation          (submodule)
subs/pcg-cpp/      reference C++ implementation        (submodule)
subs/NIST-Statistical-Test-Suite/                      (submodule)
```

Clone with submodules, or fetch them afterwards:

```sh
git clone --recurse-submodules <url>
git submodule update --init --recursive     # if already cloned
```

## License

Dual licensed under **Apache-2.0 OR MIT**, at your option — the same terms as the
reference implementations this is derived from. See `LICENSE-APACHE.txt` and
`LICENSE-MIT.txt`.

The PCG algorithms are the work of Melissa O'Neill and the PCG Project
contributors.
