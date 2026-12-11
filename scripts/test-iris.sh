#!/bin/bash
# Compiles the DecisionClock classes in the running SCO container and runs the
# ObjectScript unit tests (DecisionClock.Tests.*). Exits non-zero if any test fails
# or if no test ran at all.
set -euo pipefail
cd "$(dirname "$0")/.."

output=$(docker compose exec -T sco iris session IRIS -U SC < scripts/run-tests.iris)
summary=$(echo "$output" | grep -E "^UNITTESTS total=" || true)
echo "$output" | grep -E "^FAILED |Compilation FAILED|ERROR #" || true
echo "${summary:-UNITTESTS did not run}"

total=$(echo "$summary" | sed -n 's/.*total=\([0-9]*\).*/\1/p')
passed=$(echo "$summary" | sed -n 's/.*passed=\([0-9]*\).*/\1/p')
if [ -n "$total" ] && [ "$total" -gt 0 ] && [ "$total" = "$passed" ]; then
  exit 0
fi
echo "ObjectScript unit tests did not pass. Full output:" >&2
echo "$output" >&2
exit 1
