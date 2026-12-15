#!/bin/bash
# Installs Decision Clock as an IPM package into the running SCO container, without network
# access from the container. An alternative to scripts/bootstrap.sh with the same result.
#
# The SCO Community image records IPM 0.10.7 as installed but ships no IPM classes, so the
# zpm command does not exist. The classes are restored from the installer file inside the
# image and mapped to all namespaces. That step prints "Cannot downgrade zpm from version
# 0.10.7 to 0.10.5": the classes are compiled before that check, so the error is harmless.
set -euo pipefail
cd "$(dirname "$0")/.."

bash scripts/fetch-data.sh
bash scripts/wait-for-sco.sh

docker compose exec -T sco iris session IRIS -U %SYS <<'EOF'
if '##class(%Dictionary.CompiledClass).%ExistsId("%IPM.Main") do $system.OBJ.Load("/usr/irissys/dist/install/misc/zpm.xml", "ck-d")
zpm "enable -map -globally"
halt
EOF

docker compose exec -T sco iris session IRIS -U SC <<'EOF'
zpm "load /opt/decisionclock"
zpm "list"
halt
EOF
