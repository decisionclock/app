"""The smoke tests run against a stack that may hold decisions a person recorded.

They must never ask it to forget them all: POST /decisions/reset without an issueId does
exactly that, before any assertion can fail.
"""
import os
import re
import unittest

SMOKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "smoke")


class SmokeTestsAreSafe(unittest.TestCase):
    def test_no_smoke_test_resets_every_decision(self):
        calls = []
        for name in sorted(os.listdir(SMOKE)):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(SMOKE, name), encoding="utf-8") as f:
                text = f.read()
            # Each call of the reset route, up to the end of its statement.
            calls += [(name, match.group(0)) for match in re.finditer(r"decisions/reset[^\n]*", text)]
        self.assertTrue(calls, "the reset route is no longer smoke-tested")
        for name, call in calls:
            self.assertIn('"issueId"', call, "%s resets without a scope: %s" % (name, call))


if __name__ == "__main__":
    unittest.main()
