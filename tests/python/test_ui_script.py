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


class Layout(unittest.TestCase):
    """The page is split into views so that the first screen holds only the decisions."""

    def setUp(self):
        with open(PAGE, encoding="utf-8") as f:
            self.page = f.read()
        self.markup = self.page.split("<script>")[0]

    def test_every_tab_opens_a_section_of_the_page(self):
        tabs = re.findall(r'<button role="tab" data-view="([a-z]+)"', self.markup)
        self.assertEqual(tabs, ["brief", "whatif", "customers", "warehouse", "fefo"])
        for view in tabs:
            self.assertEqual(len(re.findall(r'<section id="%s"' % view, self.markup)), 1, view)
        # The script switches between exactly these views.
        self.assertIn('const VIEWS = ["brief", "whatif", "customers", "warehouse", "fefo"];', self.page)

    def test_only_the_decisions_are_open_at_first(self):
        hidden = re.findall(r'<section id="([a-z]+)" hidden>', self.markup)
        self.assertEqual(hidden, ["whatif", "customers", "warehouse", "fefo"])

    def test_each_block_sits_in_its_view(self):
        def section(view):
            return re.search(r'<section id="%s".*?</section>' % view, self.markup, re.S).group(0)
        for view, ids in {"brief": ["headline", "clock", "detail"], "whatif": ["news-form", "news-result"],
                          "customers": ["counts", "nothelped", "notice"], "warehouse": ["tiles", "zones", "feed"],
                          "fefo": ["f-form"]}.items():
            for name in ids:
                self.assertIn('id="%s"' % name, section(view), "%s in %s" % (name, view))
        # How the figures are made and starting over belong to every view.
        for name in ("assumptions", "reset"):
            self.assertNotIn('id="%s"' % name, "".join(section(v) for v in ("brief", "whatif", "customers", "warehouse", "fefo")))
            self.assertIn('id="%s"' % name, self.markup)

    def test_the_first_view_opens_with_the_verdict_and_the_calendar_only(self):
        hero = re.search(r'<div class="hero">.*?</div>', self.markup, re.S).group(0)
        self.assertIn('id="headline"', hero)
        self.assertIn('id="topline"', hero)
        # The controls are a quiet line above the calendar, not part of the verdict.
        for control in ('data-demand', 'id="rerun"', 'id="subline"'):
            self.assertNotIn(control, hero)
        self.assertIn('id="rerun"', self.markup)
        self.assertNotIn('id="subline"', self.markup)
        # A decision opens when its row is clicked; until then one line says so.
        self.assertIn('id="pick-hint"', self.markup)
        self.assertNotIn("state.selected = plan.decisions.find", self.page)
        legend = re.search(r'<div class="legend">.*?</div>', self.markup, re.S).group(0)
        # Red is named as the tour and the rows name it, and the striped bars are explained too.
        self.assertEqual(legend.count("<span>"), 3)
        self.assertIn("Closes within 2 days", legend)
        self.assertNotIn("Decide today", legend)
        self.assertIn("Striped: stock to inspect", legend)

    def test_the_first_view_says_what_the_product_is(self):
        hero = re.search(r'<div class="hero">.*?</div>', self.markup, re.S).group(0)
        about = re.search(r'<p class="about">(.*?)</p>', hero, re.S).group(1)
        self.assertIn("which supply decisions can still save holiday orders, and the last day each one is worth making", about)
        self.assertIn("InterSystems Supply Chain Orchestrator (SCO)", about)
        self.assertLess(hero.index('class="about"'), hero.index('id="headline"'))

    def test_a_decision_shows_what_to_do_first_and_keeps_the_rest_folded(self):
        panel = re.search(r'<div class="detail" id="detail" hidden>.*?\n    </div>\n', self.markup, re.S).group(0)
        order = [panel.index('id="%s"' % name) for name in ("d-title", "d-sub", "d-facts", "d-resolve", "d-explain", "d-orders", "d-message")]
        self.assertEqual(order, sorted(order))
        for name in ("d-explain", "d-orders", "d-message"):
            self.assertRegex(panel, r'<details[^>]*id="%s"' % name)
            self.assertNotRegex(panel, r'<details[^>]*id="%s"[^>]* open' % name)
        # The note and Do it / Don't appear once a common decision or Other is picked.
        self.assertIn('id="resolve" hidden', self.page)
        self.assertIn("Other…", self.page)
        # A hidden element stays hidden whatever its class lays out.
        self.assertIn("[hidden] { display: none !important; }", self.page)

    def test_the_tour_points_at_things_that_exist(self):
        steps = re.findall(r'\{at: "([^"]+)", title:', self.page)
        self.assertTrue(2 <= len(steps) <= 6, steps)
        for selector in steps:
            for name in re.findall(r"#([\w-]+)", selector):
                self.assertIn('id="%s"' % name, self.markup, selector)
            for view in re.findall(r"data-view=(\w+)", selector):
                self.assertIn('data-view="%s"' % view, self.markup, selector)
            for cls in re.findall(r"\.([\w-]+)", selector):
                self.assertRegex(self.markup, r'class="[^"]*\b%s\b' % cls, selector)


if __name__ == "__main__":
    unittest.main()
