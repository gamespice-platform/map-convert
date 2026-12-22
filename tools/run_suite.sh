#!/usr/bin/env bash
# Every suite, one process each (as CI runs them): failures and skips are listed, exit 1 on any failure.
set -u
cd "$(dirname "$0")/.." || exit 2
export PYTHONDONTWRITEBYTECODE=1
n=0 fail=0
for t in tests/test_*.py; do
	n=$((n + 1))
	if out=$(timeout 900 python3 -P -m unittest discover -s tests -t tests -p "$(basename "$t")" 2>&1); then
		skip=$(grep -oE '^OK \(skipped=[0-9]+' <<<"$out" | grep -oE '[0-9]+$')
		[ -z "$skip" ] || echo "skip $t: $skip"
	else
		fail=$((fail + 1))
		echo "FAIL $t"
		tail -15 <<<"$out"
	fi
done
echo "suite: $n files, $fail failed"
[ "$fail" = 0 ]
