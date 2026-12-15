"""The IPM module descriptor must list exactly the classes in src/.

Classes in src-deferred/ depend on SCO objects created during setup, and unit tests are not
part of the product: if either got into the package, a fresh install would not compile.
"""
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def classes(folder):
    found = set()
    for path, _, files in os.walk(os.path.join(ROOT, folder)):
        for name in files:
            if name.endswith(".cls"):
                relative = os.path.relpath(os.path.join(path, name), os.path.join(ROOT, folder))
                found.add(relative[:-4].replace(os.sep, "."))
    return found


def covered(resources, name):
    return any(name == r[:-4] if r.endswith(".CLS") else name.startswith(r[:-4] + ".") for r in resources)


class ModuleDescriptor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "module.xml"), encoding="utf-8") as f:
            cls.xml = f.read()
        cls.resources = re.findall(r'<Resource Name="([^"]+)"', cls.xml)

    def test_every_class_in_src_is_in_the_package(self):
        self.assertEqual([c for c in sorted(classes("src")) if not covered(self.resources, c)], [])

    def test_deferred_classes_and_tests_are_not_compiled_with_the_package(self):
        self.assertEqual([c for c in sorted(classes("src-deferred")) if covered(self.resources, c)], [])
        self.assertFalse(covered(self.resources, "DecisionClock.Tests.FefoTest"))

    def test_every_resource_exists(self):
        present = classes("src")
        for resource in self.resources:
            if resource.endswith(".CLS"):
                self.assertIn(resource[:-4], present)
            else:
                self.assertTrue(any(c.startswith(resource[:-4] + ".") for c in present), resource)

    def test_copied_folders_exist(self):
        for folder in re.findall(r'<FileCopy Name="([^"]+)"', self.xml):
            self.assertTrue(os.path.isdir(os.path.join(ROOT, folder)), folder)


class InstallScripts(unittest.TestCase):
    """`make up` returns before SCO accepts sessions, so `make bootstrap` and `make ipm`
    must both wait for it: on an empty volume the first session otherwise fails with
    "Instance is not running"."""

    def test_both_install_scripts_wait_for_sco_before_their_first_session(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "scripts", "wait-for-sco.sh")))
        for name in ("bootstrap.sh", "ipm-install.sh"):
            with open(os.path.join(ROOT, "scripts", name), encoding="utf-8") as f:
                script = f.read()
            self.assertIn("bash scripts/wait-for-sco.sh", script, name)
            self.assertLess(script.index("bash scripts/wait-for-sco.sh"), script.index("iris session"), name)


if __name__ == "__main__":
    unittest.main()
