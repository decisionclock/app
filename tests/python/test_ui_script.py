"""The interface is one HTML file with one script. A syntax error in it leaves the page
blank while every server test still passes, so the script is parsed here."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

PAGE = os.path.join(os.path.dirname(__file__), "..", "..", "ui", "index.html")


class Script(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_page_script_parses(self):
        with open(PAGE, encoding="utf-8") as f:
            scripts = re.findall(r"<script>(.*?)</script>", f.read(), re.S)
        self.assertTrue(scripts)
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as out:
            out.write(max(scripts, key=len))
        try:
            result = subprocess.run(["node", "--check", out.name], capture_output=True, text=True)
        finally:
            os.unlink(out.name)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
