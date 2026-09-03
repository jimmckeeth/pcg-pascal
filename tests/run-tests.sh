#!/bin/sh
#
# PCG Random Number Generation, Object Pascal Edition.
#
# SPDX-License-Identifier: (Apache-2.0 OR MIT)
#
# Diffs the output of each built check program against the golden output in
# expected/, which was captured from the reference C implementation.
#
# Exit status: 0 if every built program matches, 1 otherwise.  Programs that
# have not been built yet are reported but do not fail the run -- during the
# port, most of them will not exist.

set -u

verbose=0
[ "${1:-}" = '-v' ] && verbose=1

cd "$(dirname "$0")" || exit 1

rm -rf actual
mkdir -p actual/low actual/high

matched=0
mismatched=0
notbuilt=0
mismatched_names=''
notbuilt_names=''

# Run every program that has a golden file to compare against.
for expfile in expected/low/*.out expected/high/*.out; do
    [ -e "$expfile" ] || continue
    group=$(basename "$(dirname "$expfile")")     # low | high
    name=$(basename "$expfile" .out)              # check-pcg32
    prog="$group/$name"

    if [ ! -x "$prog" ]; then
        notbuilt=$((notbuilt + 1))
        notbuilt_names="$notbuilt_names $group/$name"
        continue
    fi

    if ! "./$prog" > "actual/$group/$name.out" 2>/dev/null; then
        # A program that exits non-zero (e.g. no 128-bit support compiled in)
        # leaves output we should not diff.
        rm -f "actual/$group/$name.out"
        mismatched=$((mismatched + 1))
        mismatched_names="$mismatched_names $group/$name(exit)"
        continue
    fi

    if diff -u "$expfile" "actual/$group/$name.out" > "actual/$group/$name.diff"; then
        rm -f "actual/$group/$name.diff"
        matched=$((matched + 1))
    else
        mismatched=$((mismatched + 1))
        mismatched_names="$mismatched_names $group/$name"
    fi
done

# The 'unique' stream style seeds its increment from the address of the state
# variable, so its output is not reproducible and has no golden file.  Run these
# for crash-freedom only and discard what they print.
unique_run=0
unique_failed=''
for prog in low/check-unique-* high/check-pcg32u high/check-pcg64u; do
    [ -x "$prog" ] || continue
    unique_run=$((unique_run + 1))
    if ! "./$prog" > /dev/null 2>&1; then
        unique_failed="$unique_failed $prog"
    fi
done

echo "PCG Pascal check suite"
echo "----------------------"
printf '  matched     %3d\n' "$matched"
printf '  MISMATCHED  %3d\n' "$mismatched"
printf '  not built   %3d\n' "$notbuilt"
[ "$unique_run" -gt 0 ] && printf "  unique      %3d ran (nondeterministic; not diffed)\\n" "$unique_run"
echo ''

status=0

if [ -n "$mismatched_names" ]; then
    echo 'Mismatched:'
    for n in $mismatched_names; do echo "  $n"; done
    echo ''
    echo 'Diffs are in tests/actual/<group>/<name>.diff'
    echo ''
    status=1
fi

if [ -n "$unique_failed" ]; then
    echo 'Unique-variant programs that exited non-zero:'
    for n in $unique_failed; do echo "  $n"; done
    echo ''
    status=1
fi

if [ "$notbuilt" -gt 0 ] && [ "$matched" -eq 0 ] && [ "$mismatched" -eq 0 ]; then
    echo 'No check programs have been built yet -- run "make" first.'
    echo 'If the port has not reached this variant yet, that is expected.'
elif [ -n "$notbuilt_names" ]; then
    if [ "$notbuilt" -le 12 ] || [ "$verbose" -eq 1 ]; then
        echo 'Not built (not yet ported, or "make" not run):'
        for n in $notbuilt_names; do echo "  $n"; done
    else
        echo "Not built: $notbuilt variants (not yet ported, or \"make\" not run)."
        echo 'Run "sh tests/run-tests.sh -v" to list them.'
    fi
    echo ''
fi

if [ "$status" -eq 0 ] && [ "$matched" -gt 0 ]; then
    if [ "$notbuilt" -eq 0 ]; then
        echo 'All tests succeeded.'
    else
        echo "All $matched built tests succeeded."
    fi
fi

exit $status
