/// Access to the decisionclock Python package from ObjectScript.
Class DecisionClock.Py
{

/// Calls decisionclock.<module>.<function>(payload) where both sides exchange JSON text.
ClassMethod CallJson(module As %String, function As %String, payload As %String) As %String [ Language = python ]
{
    import importlib
    import sys
    import iris
    path = iris.cls("DecisionClock.Config").PythonPath()
    if path not in sys.path:
        sys.path.insert(0, path)
    return getattr(importlib.import_module("decisionclock." + module), function)(payload)
}

}
