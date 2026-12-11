"""Smoke tests against a running, bootstrapped SCO stack (make up && make bootstrap).

Run with:  python3 -m unittest discover -s tests/smoke -v
Connection settings come from the environment; the defaults are the documented
development credentials of SCO Community Edition.
"""
import base64
import json
import os
import unittest
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:%s" % os.environ.get("SCO_WEB_PORT", "52773")
NAMESPACE = os.environ.get("SCO_NAMESPACE", "SC")
USER = os.environ.get("SCO_USER", "SuperUser")
PASSWORD = os.environ.get("SCO_PASSWORD", "SYS")


def call(path, method="GET", body=None, root=None):
    """Returns (status, text) for a request to /api/<namespace>/<path> (or <root>/<path>)."""
    token = base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
    request = urllib.request.Request(
        f"{BASE}{root or '/api/' + NAMESPACE}/{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Basic {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.read().decode()


def api(path, method="GET", body=None):
    """Returns (status, parsed JSON) for a request to the DecisionClock API."""
    status, text = call(path, method, body, root="/decisionclock/api")
    try:
        return status, json.loads(text)
    except ValueError:
        raise AssertionError(f"{path}: {status}, not JSON: {text[:300]}")


class ScoPlatform(unittest.TestCase):
    def test_backend_version_is_the_required_one(self):
        status, text = call("scdata/v1/backend-version")
        self.assertEqual(status, 200, text)
        self.assertTrue(text.strip().startswith("1.7.3"), text)

    def test_contest_suppliers_are_loaded(self):
        status, text = call("scdata/v1/suppliers?pageSize=50")
        self.assertEqual(status, 200, text)
        self.assertEqual(len(json.loads(text)), 6)

    def test_bill_of_materials_is_loaded(self):
        status, text = call("scdata/v1/billofmaterials?pageSize=100")
        self.assertEqual(status, 200, text)
        self.assertEqual(len(json.loads(text)), 39)


if __name__ == "__main__":
    unittest.main()
