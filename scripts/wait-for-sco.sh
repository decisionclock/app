#!/bin/bash
# Waits until the SCO container accepts sessions and its production runs.
# "running" in qlist comes before the SC namespace and the production are usable,
# so a session in the SC namespace that sees the running production is required too.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "Waiting for SCO to accept connections..."
for attempt in $(seq 1 90); do
  if docker compose exec -T sco iris qlist IRIS 2>/dev/null | grep -q '\^running' \
    && printf 'write "PRODUCTION=",##class(Ens.Director).IsProductionRunning()\nhalt\n' \
      | docker compose exec -T sco iris session IRIS -U SC 2>/dev/null | grep -q 'PRODUCTION=1'; then
    exit 0
  fi
  sleep 2
done
echo "SCO did not become ready within 3 minutes. See: make logs" >&2
exit 1
