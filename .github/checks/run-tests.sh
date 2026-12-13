#!/usr/bin/env bash
# The Python tests, one file per process, several at a time.
#
#   .github/checks/run-tests.sh            all of them
#   .github/checks/run-tests.sh test_dock  only the files whose name contains the words
#   WILLE_TEST_JOBS=4 .github/checks/run-tests.sh
#
# Each file is a separate `python3 -m unittest` run, so a slow one does not hold up the
# others; the output of a file is shown only when it fails. Exit status 1 if any fails.
set -u

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P) || exit 1
cd "$root" || exit 1
jobs="${WILLE_TEST_JOBS:-$(nproc 2>/dev/null || echo 2)}"
out=$(mktemp -d) || exit 1
trap 'rm -rf -- "$out"' EXIT

files=()
for file in .github/checks/tests/test_*.py; do
    if (($# == 0)); then
        files+=("$file")
        continue
    fi
    for word in "$@"; do
        [[ "$file" == *"$word"* ]] && { files+=("$file"); break; }
    done
done
((${#files[@]})) || { echo "no test file matches" >&2; exit 1; }

export out
run_one() {
    local file="$1" name
    name=$(basename -- "$file" .py)
    if python3 -B -m unittest discover -s .github/checks/tests -p "$(basename -- "$file")" >"$out/$name.log" 2>&1; then
        echo ok >"$out/$name.status"
    else
        echo fail >"$out/$name.status"
    fi
}
export -f run_one

start=$SECONDS
printf '%s\0' "${files[@]}" | xargs -0 -n 1 -P "$jobs" bash -c 'run_one "$0"'

failed=0 total=0 ran=0
for file in "${files[@]}"; do
    name=$(basename -- "$file" .py)
    total=$((total + 1))
    n=$(grep -m1 -oE '^Ran [0-9]+' "$out/$name.log" | grep -oE '[0-9]+' || echo 0)
    ran=$((ran + n))
    if [[ "$(cat "$out/$name.status" 2>/dev/null)" != ok ]]; then
        failed=$((failed + 1))
        printf '\n=== %s FAILED ===\n' "$name"
        cat "$out/$name.log"
    fi
done
printf 'Python tests: %d tests in %d files, %d failed (%ds, %d at a time)\n' \
    "$ran" "$total" "$failed" "$((SECONDS - start))" "$jobs"
((failed == 0))
