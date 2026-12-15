#!/bin/bash
# Prepares a bootstrapped stack for a public demo host. Run on the host, after `make bootstrap`
# and before the proxy is started. Safe to run again: the passwords are generated once.
#
#   1. Replaces the default password of every privileged built-in account.
#   2. Creates the role DecisionClockDemo and the account "demo" for visitors: the SC database,
#      the IRIS BI viewer and the SQL tables of SCO and Decision Clock. No %Development,
#      no management portal.
#
# The passwords are kept in $SECRETS (root only), outside the directory mounted into the container.
# Not changed: CSPSystem, the account the web gateway connects with (it has no roles).
set -euo pipefail
cd "$(dirname "$0")/.."

SECRETS=${SECRETS:-$HOME/decisionclock-secrets.env}
umask 077
if [ ! -f "$SECRETS" ]; then
  {
    echo "ADMIN_PASSWORD=$(openssl rand -hex 16)"
    echo "DEMO_USER=demo"
    echo "DEMO_PASSWORD=clock-$(openssl rand -hex 4)"
  } > "$SECRETS"
fi
# shellcheck disable=SC1090
. "$SECRETS"

docker compose exec -T sco iris session IRIS -U %SYS <<EOF | grep -E '^(HARDEN|ERROR)' || true
set admin = "$ADMIN_PASSWORD", demo = "$DEMO_USER", demoPassword = "$DEMO_PASSWORD"
for name = "SuperUser", "_SYSTEM", "Admin", "_Ensemble", "irisowner" { kill p  set p("Password") = admin  set sc = ##class(Security.Users).Modify(name, .p)  write !, "HARDEN password ", name, ": ", \$select(sc = 1: "changed", 1: \$system.Status.GetErrorText(sc)) }
set resources = "%DB_SC:RW,%DB_IRISTEMP:RW,%DeepSee_Portal:U,%Ens_Portal:U,SC_BI_API:RWU,SC_Data_API:R"
set granted = "SC_SC_KPI_Select,SC_SC_Dictionary_Select"
if ##class(Security.Roles).Exists("DecisionClockDemo") { kill p  set p("Resources") = resources, p("GrantedRoles") = granted  set sc = ##class(Security.Roles).Modify("DecisionClockDemo", .p) } else { set sc = ##class(Security.Roles).Create("DecisionClockDemo", "Visitors of the public Decision Clock demo", resources, granted) }
write !, "HARDEN role DecisionClockDemo: ", \$select(sc = 1: "ready", 1: \$system.Status.GetErrorText(sc))
kill p  set p("Roles") = "DecisionClockDemo", p("Password") = demoPassword, p("Enabled") = 1, p("ChangePassword") = 0, p("PasswordNeverExpires") = 1, p("NameSpace") = "SC", p("FullName") = "Decision Clock demo visitor"
if ##class(Security.Users).Exists(demo) { set sc = ##class(Security.Users).Modify(demo, .p) } else { set sc = ##class(Security.Users).Create(demo, "DecisionClockDemo", demoPassword, "Decision Clock demo visitor", "SC") if sc = 1 { set sc = ##class(Security.Users).Modify(demo, .p) } }
write !, "HARDEN user ", demo, ": ", \$select(sc = 1: "ready", 1: \$system.Status.GetErrorText(sc))
set \$namespace = "SC"
set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT DISTINCT TABLE_SCHEMA FROM INFORMATION_SCHEMA.TABLES WHERE UPPER(TABLE_SCHEMA) %STARTSWITH 'SC_' OR UPPER(TABLE_SCHEMA) %STARTSWITH 'DECISIONCLOCK'")
set (ok, failed) = 0
while rs.%Next() { set g = ##class(%SQL.Statement).%ExecDirect(, "GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA "_rs.%GetData(1)_" TO DecisionClockDemo")  if g.%SQLCODE < 0 { set failed = failed + 1  write !, "ERROR grant ", rs.%GetData(1), ": ", g.%Message } else { set ok = ok + 1 } }
write !, "HARDEN SQL schemas granted: ", ok, ", failed: ", failed
write !, "HARDEN default SuperUser password still valid: ", \$system.Security.CheckUserPassword("SuperUser", "SYS"), !
halt
EOF

echo "Passwords are in $SECRETS"
