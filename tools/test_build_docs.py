"""Tests of tools/build_docs.py. Run: python3 tools/test_build_docs.py"""
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_docs as b  # noqa: E402


def render(text):
    return b.render(b.blocks(text.split("\n")), lambda t: t, iter(["a1", "a2", "a3"]))


class Markdown(unittest.TestCase):
    def test_escapes_html(self):
        self.assertEqual(render("a & b `<id>.sqlite`"), "<p>a &amp; b <code>&lt;id&gt;.sqlite</code></p>")
        self.assertIn("&lt;script&gt;", render("```\n<script>\n```"))

    def test_code_keeps_markup(self):
        self.assertEqual(render("`**a** [b](c)`"), "<p><code>**a** [b](c)</code></p>")

    def test_tight_and_loose_lists(self):
        self.assertEqual(render("- a\n- b"), "<ul>\n<li>a</li>\n<li>b</li>\n</ul>")
        self.assertIn("<li><p>a</p></li>", render("- a\n\n- b"))

    def test_code_block_and_list_inside_an_item(self):
        out = render("1. Do:\n\n   ```bash\n   run  it\n\n   again\n   ```\n\n   - x\n2. Next")
        self.assertIn("<code>run  it\n\nagain</code>", out)
        self.assertIn("<ul>\n<li>x</li>\n</ul>", out)
        self.assertEqual(out.count("<ol"), 1)

    def test_list_that_does_not_start_at_one(self):
        self.assertIn('<ol start="3">', render("3. c"))

    def test_bare_addresses_stop_before_japanese(self):
        self.assertIn('<a href="mailto:hello@lychnion.com">hello@lychnion.com</a>へ', render("hello@lychnion.comへ"))
        self.assertIn('<a href="https://github.com/lychnion/lychnion/issues/new/choose">',
                      render("フォーム github.com/lychnion/lychnion/issues/new/choose で"))
        self.assertIn('<a href="https://github.com/lychnion/x">github.com/lychnion/x</a>.',
                      render("github.com/lychnion/x."))

    def test_unknown_markdown_stops(self):
        for text in ("| a | b |", "> quote", "![x](y.png)", "<b>x</b>", "a *b* c", "a _b_ c", "* x", "---",
                     "Title\n---", "a \\* b", "    code", "- a\nlazy", "```\nopen", "a  \nb", "x &amp; y",
                     "[a][b]\n\n[b]: c"):
            with self.subTest(text), self.assertRaises(b.Unsupported):
                render(text)


class Site(unittest.TestCase):
    def test_link_targets(self):
        source = b.Source.__new__(b.Source)
        source.repo, source.commit = "lychnion", "c" * 40
        resolve = source.resolver("docs/a.md")
        self.assertEqual(resolve("../help/README.md#x"), source.url("help/README.md#x"))
        self.assertEqual(resolve("#here"), "#here")
        for target in ("javascript:alert(1)", "http://example.com", "/etc"):
            with self.subTest(target), self.assertRaises(b.Unsupported):
                resolve(target)

    def test_broken_links_are_found(self):
        site = {"x/index.html": '<a href="../y/">',
                "y/index.html": '<h2 id="a"></h2><a href="#b"><a href="../x/#c">'}
        self.assertEqual(len(b.broken_links(site)), 2)
        self.assertEqual(len(b.broken_links({"x/index.html": '<a href="../no/">'})), 1)
        good = {"x/index.html": '<h2 id="a"></h2><a href="./#a"><a href="https://a.b/">'}
        self.assertEqual(b.broken_links(good), [])


if __name__ == "__main__":
    unittest.main()
