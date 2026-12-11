#!/bin/bash
# Prepares a running SCO container for Decision Clock: fetches the contest dataset,
# compiles the DecisionClock classes and loads the data. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

bash scripts/fetch-data.sh

echo "Waiting for SCO to accept connections..."
# "running" in qlist comes before the SC namespace and the production are usable,
# so also require a session in the SC namespace that sees the running production.
for attempt in $(seq 1 90); do
  if docker compose exec -T sco iris qlist IRIS 2>/dev/null | grep -q '\^running' \
    && printf 'write "PRODUCTION=",##class(Ens.Director).IsProductionRunning()\nhalt\n' \
      | docker compose exec -T sco iris session IRIS -U SC 2>/dev/null | grep -q 'PRODUCTION=1'; then
    ready=1
    break
  fi
  sleep 2
done
if [ "${ready:-0}" != "1" ]; then
  echo "SCO did not become ready within 3 minutes. See: make logs" >&2
  exit 1
fi

docker compose exec -T sco iris session IRIS -U SC <<'EOF'
set sc = $system.OBJ.LoadDir("/opt/decisionclock/src/", "ck", .errors, 1)
if 'sc { write !, "Compilation FAILED", ! do $system.Process.Terminate(, 1) }
do ##class(DecisionClock.Setup).Run("/opt/decisionclock/data/contest/")
halt
EOF
