#!/bin/bash
# Prepares a running SCO container for Decision Clock: fetches the contest dataset,
# compiles the DecisionClock classes and loads the data. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."

bash scripts/fetch-data.sh

bash scripts/wait-for-sco.sh

docker compose exec -T sco iris session IRIS -U SC <<'EOF'
set sc = $system.OBJ.LoadDir("/opt/decisionclock/src/", "ck", .errors, 1)
if 'sc { write !, "Compilation FAILED", ! do $system.Process.Terminate(, 1) }
do ##class(DecisionClock.Setup).Run("/opt/decisionclock/data/contest/")
halt
EOF
