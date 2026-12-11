/// Repeatable setup of the SCO namespace for Decision Clock.
/// Loads the CrunchCo contest dataset and checks that every table has the expected row count.
Class DecisionClock.Setup
{

/// Row counts of the contest dataset at the commit pinned in scripts/fetch-data.sh.
Parameter EXPECTED = "Location:17,Carrier:3,Product:24,Customer:10,Supplier:6,InventoryThreshold:24,ProductInventory:120,SalesOrder:3620,SalesOrderLine:7161,SalesShipment:4204,SalesShipmentLine:6625,PurchaseOrder:1510,PurchaseOrderLine:2974,SupplyShipment:1777,SupplyShipmentLine:2786,DemandPlan:38,BOM:39";

/// Entry point for scripts/bootstrap.sh. Ends the process with exit code 1 on failure
/// so the calling shell script can stop.
ClassMethod Run(dir As %String, root As %String = "/opt/decisionclock/")
{
    set sc = ..Install(dir, root)
    if $$$ISERR(sc) {
        write !, "DecisionClock bootstrap FAILED: ", $system.Status.GetErrorText(sc), !
        do $system.Process.Terminate(, 1)
        return
    }
    write !, "DecisionClock bootstrap: OK", !
}

/// Entry point for the IPM package (module.xml). root is where the package put its files,
/// dir is where the contest CSV files are looked for. They are not part of the package:
/// when they are not in dir, the dataset must already be loaded into SCO. When neither is
/// true the classes stay installed and the remaining step is printed, so the package
/// installs cleanly and nothing half-configured is left behind.
ClassMethod InstallPackage(root As %String, dir As %String = "") As %Status
{
    if '##class(%File).Exists(dir_"BOM.csv") && ((..Count("SalesOrder") = 0) || (..Count("BOM") = 0)) {
        write !, "Decision Clock: classes installed, setup NOT run - the contest dataset is not in SCO.", !
        write "Download the CSV files (see scripts/fetch-data.sh in the repository) and run:", !
        write "  do ##class(DecisionClock.Setup).Run(""<folder with the CSV files>/"", """, root, """)", !
        return $$$OK
    }
    // IPM installs inside a transaction and commits it afterwards. The setup ends the
    // caller's transaction (the weather poll through the production does, at least), so
    // the level IPM expects is put back.
    set level = $tlevel
    set sc = ..Install(dir, root)
    while $tlevel < level { tstart }
    if $$$ISOK(sc) write !, "DecisionClock bootstrap: OK", !
    return sc
}

/// The whole setup. Safe to repeat. root is the folder that holds python/, ui/,
/// data/synthetic/ and src-deferred/.
ClassMethod Install(dir As %String, root As %String) As %Status
{
    set ^DecisionClock.Config("pythonPath") = root_"python"
    set ^DecisionClock.Config("uiFile") = root_"ui/index.html"
    set sc = ..AllowDefaultLogins()
    if $$$ISOK(sc) set sc = ..LoadContestData(dir)
    if $$$ISOK(sc) && ##class(%File).Exists(dir_"BOM.csv") set sc = ..LoadBOM(dir_"BOM.csv")
    if $$$ISOK(sc) set sc = ..Verify()
    if $$$ISOK(sc) set sc = ##class(DecisionClock.Humidity.Model).Install()
    if $$$ISOK(sc) set sc = ##class(DecisionClock.Humidity.Zones).Load(root_"data/synthetic/zone-humidity")
    if $$$ISOK(sc) set sc = ..LoadDeferred(root_"src-deferred/")
    if $$$ISOK(sc) set sc = ..BuildCubes()
    if $$$ISOK(sc) set sc = ##class(DecisionClock.Kpi).Install()
    if $$$ISOK(sc) set sc = ..AddProductionItems()
    if $$$ISOK(sc) set sc = ..CreateWebApp()
    if $$$ISOK(sc) set sc = ..EnableAnalytics()
    if $$$ISOK(sc) set sc = ..PollWeather()
    if $$$ISOK(sc) set sc = ..Simulate()
    return sc
}

/// A fresh SCO Community container marks every built-in account "change password at next
/// login", which makes all REST calls answer 401. This clears that flag; the passwords
/// themselves are not changed. Meant for the local development container only.
ClassMethod AllowDefaultLogins() As %Status
{
    new $namespace
    set $namespace = "%SYS"
    return ##class(Security.Users).UnExpireUserPasswords("*")
}

/// Loads the dataset with SCO's own loader. Skipped when the data is already there,
/// so a second run does not create duplicates.
ClassMethod LoadContestData(dir As %String) As %Status
{
    if ..Count("SalesOrder") > 0 {
        write "Contest data already loaded, skipping.", !
        return $$$OK
    }
    return ##class(SC.Core.Util.DataLoader).LoadData(dir)
}

/// Loads the bill of materials. SC.Core.Util.DataLoader.LoadData does not load BOM.csv,
/// and DataLoader.LoadBOM rejects the header of the contest file, so the file is read here.
/// Rows whose uid already exists are left untouched.
ClassMethod LoadBOM(file As %String) As %Status
{
    try {
        set rows = [].%FromJSON(..ReadBOM(file))
    } catch ex {
        return $$$ERROR($$$GeneralError, "Cannot read "_file_": "_ex.DisplayString())
    }
    set added = 0
    set it = rows.%GetIterator()
    while it.%GetNext(.key, .row) {
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM SC_Data.BOM WHERE uid = ?", row.uid)
        do rs.%Next()
        if rs.n > 0 continue
        set rs = ##class(%SQL.Statement).%ExecDirect(, "INSERT INTO SC_Data.BOM (uid, productId, itemId, parentItemId, quantity, unitOfMeasure, isAlternate, substituteFor) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row.uid, row.productId, row.itemId, row.parentItemId, row.quantity, row.unitOfMeasure, row.isAlternate, row.substituteFor)
        if rs.%SQLCODE < 0 {
            return $$$ERROR($$$GeneralError, "BOM row "_row.uid_": SQLCODE "_rs.%SQLCODE_" "_rs.%Message)
        }
        set added = added + 1
    }
    write "BOM: ", added, " rows added, ", rows.%Size() - added, " already present.", !
    return $$$OK
}

/// Reads BOM.csv and returns its rows as a JSON array with SCO property names.
/// Header names are matched ignoring case and spaces ("Parent Item Id" = parentItemId).
ClassMethod ReadBOM(file As %String) As %String [ Language = python ]
{
    import csv
    import json

    rows = []
    with open(file, newline="", encoding="utf-8-sig") as f:
        for raw in csv.DictReader(f):
            r = {k.strip().lower().replace(" ", ""): (v or "").strip() for k, v in raw.items()}
            rows.append({
                "uid": r["bomid"],
                "productId": r["productid"],
                "itemId": r["itemid"],
                "parentItemId": r.get("parentitemid", ""),
                "quantity": r["quantity"],
                "unitOfMeasure": r.get("unitofmeasure", ""),
                "isAlternate": 1 if r.get("isalternate", "").lower() in ("yes", "true", "1") else 0,
                "substituteFor": r.get("substitutefor", ""),
            })
    return json.dumps(rows)
}

/// Creates (or updates) the REST web application /decisionclock/api in this namespace.
/// Password authentication only: callers use an SCO account.
ClassMethod CreateWebApp(name As %String = "/decisionclock/api") As %Status
{
    set properties("NameSpace") = $namespace
    set properties("DispatchClass") = "DecisionClock.REST.Api"
    set properties("AutheEnabled") = 32
    set properties("Enabled") = 1
    set properties("Description") = "Decision Clock REST API"
    new $namespace
    set $namespace = "%SYS"
    if ##class(Security.Applications).Exists(name) {
        set sc = ##class(Security.Applications).Modify(name, .properties)
    } else {
        set sc = ##class(Security.Applications).Create(name, .properties)
    }
    if $$$ISOK(sc) write "Web application ", name, ": ready", !
    return sc
}

/// Compiles the classes that depend on custom SCO objects (cubes over SC.Data.Humidity*).
/// They cannot be compiled with the rest because those objects are created during setup.
ClassMethod LoadDeferred(dir As %String) As %Status
{
    return $system.OBJ.LoadDir(dir, "ck-d", .errors, 1)
}

/// Adds the DecisionClock business hosts to the running SCO production.
ClassMethod AddProductionItems() As %Status
{
    set name = ##class(Ens.Director).GetActiveProductionName()
    if name = "" return $$$ERROR($$$GeneralError, "No SCO production is running")
    set production = ##class(Ens.Config.Production).%OpenId(name)
    if '$isobject(production) return $$$ERROR($$$GeneralError, "Cannot open production "_name)
    set changed = 0
    for spec = "Decision Clock Weather Feed|DecisionClock.Humidity.FeedService|3600", "Decision Clock Humidity Process|DecisionClock.Humidity.Process|" {
        set itemName = $piece(spec, "|", 1)
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM Ens_Config.Item WHERE Production = ? AND Name = ?", name, itemName)
        do rs.%Next()
        if rs.n > 0 continue
        set item = ##class(Ens.Config.Item).%New()
        set item.Name = itemName
        set item.ClassName = $piece(spec, "|", 2)
        set item.Category = "DecisionClock"
        set item.Enabled = 1
        set item.PoolSize = 1
        if $piece(spec, "|", 3) '= "" {
            set setting = ##class(Ens.Config.Setting).%New()
            set setting.Target = "Adapter"
            set setting.Name = "CallInterval"
            set setting.Value = $piece(spec, "|", 3)
            do item.Settings.Insert(setting)
        }
        do production.Items.Insert(item)
        set changed = 1
    }
    if changed {
        set sc = production.%Save()
        if $$$ISERR(sc) return sc
        set sc = ##class(Ens.Director).UpdateProduction()
        if $$$ISERR(sc) return sc
    }
    write "Production ", name, ": DecisionClock items ", $select(changed: "added", 1: "already present"), !
    return $$$OK
}

/// Runs one weather poll through the production so the humidity data is there right after setup.
/// A feed that cannot be reached is reported but does not fail the setup: the rest of the
/// application works without it and shows the feed as unavailable.
/// Runs the decision plan once for each demand mode, so the interface opens with a result.
/// A failure is reported but does not fail the setup: the first page view runs it instead.
ClassMethod Simulate() As %Status
{
    for demand = "plan", "firm" {
        try {
            set params = {"demand": (demand)}
            set problem = ##class(DecisionClock.Simulation).Validate(params)
            if problem '= "" throw ##class(%Exception.General).%New("DecisionClock", 5001, , problem)
            set result = ##class(DecisionClock.Simulation).Run(params)
            write "Decision plan (", demand, "): simulation ", result.id, ", ", result.baseline.expectedLate, " expected late of ", result.baseline.ordersInScope, ", ", result.seconds, " s", !
        } catch ex {
            write "Decision plan (", demand, "): NOT AVAILABLE - ", ex.DisplayString(), !
        }
    }
    return $$$OK
}

ClassMethod PollWeather() As %Status
{
    set sc = ##class(DecisionClock.Humidity.Pipeline).PollNow()
    if $$$ISERR(sc) {
        write "Weather feed: NOT AVAILABLE - ", $system.Status.GetErrorText(sc), !
        return $$$OK
    }
    write "Weather feed: ", $get(^DecisionClock.Feed("weather", "lastResult")), !
    return $$$OK
}

/// SCO Community Edition ships the namespace web application with IRIS BI switched off, so
/// its dashboard pages answer 403. This switches it on for the namespace's default application.
ClassMethod EnableAnalytics() As %Status
{
    set name = $system.CSP.GetDefaultApp($namespace)
    if name = "" return $$$ERROR($$$GeneralError, "Namespace "_$namespace_" has no default web application")
    set dashboards = 0
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM %DeepSee_Dashboard.Definition WHERE folderName = 'DecisionClock'")
    if rs.%Next() set dashboards = rs.n
    new $namespace
    set $namespace = "%SYS"
    set properties("DeepSeeEnabled") = 1
    set sc = ##class(Security.Applications).Modify(name, .properties)
    if $$$ISOK(sc) write "IRIS BI: enabled for ", name, ", DecisionClock dashboards: ", dashboards, !
    return sc
}

/// Builds every DecisionClock cube from scratch. The data is a fixed snapshot,
/// so a full build on each bootstrap is enough; nothing is synchronised later.
ClassMethod BuildCubes() As %Status
{
    for cube = "DecisionClockSupplierDelivery", "DecisionClockInventory", "DecisionClockSalesOrder", "DecisionClockSalesOrderLine" {
        set sc = ##class(%DeepSee.Utils).%BuildCube(cube, 0, 0)
        if $$$ISERR(sc) return sc
        write "Cube ", cube, ": ", ##class(%DeepSee.Utils).%GetCubeFactCount(cube), " facts", !
    }
    return $$$OK
}

/// Compares the row count of every dataset table with EXPECTED.
ClassMethod Verify() As %Status
{
    set problems = ""
    for i = 1:1:$length(..#EXPECTED, ",") {
        set pair = $piece(..#EXPECTED, ",", i)
        set table = $piece(pair, ":", 1), expected = $piece(pair, ":", 2)
        set actual = ..Count(table)
        write $justify(table, 20), ": ", actual, $select(actual = expected: "", 1: "   <-- expected "_expected), !
        if actual '= expected set problems = problems_$select(problems = "": "", 1: ", ")_table_" "_actual_"/"_expected
    }
    if problems '= "" return $$$ERROR($$$GeneralError, "Row counts differ from the contest dataset: "_problems)
    return $$$OK
}

/// Number of rows in an SC_Data table, or -1 if the table cannot be read.
ClassMethod Count(table As %String) As %Integer
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM SC_Data."_table)
    if rs.%SQLCODE < 0 return -1
    do rs.%Next()
    return rs.n
}

}
