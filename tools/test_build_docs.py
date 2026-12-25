"""Tests of tools/build_docs.py. Run: python3 tools/test_build_docs.py"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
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

    def test_whole_address_is_linked(self):
        self.assertIn('href="https://github.com/lychnion/x/issues?q=1#a"', render("github.com/lychnion/x/issues?q=1#a."))

    def test_japanese_code_is_marked(self):
        self.assertIn('<code lang="ja">関連リンク</code>', render("`関連リンク`"))
        self.assertIn("<code>--name 関連</code>", render("`--name 関連`"))

    def test_unknown_markdown_stops(self):
        for text in ("| a | b |", "> quote", "![x](y.png)", "<b>x</b>", "a *b* c", "a _b_ c", "* x", "---",
                     "Title\n---", "a \\* b", "    code", "- a\nlazy", "```\nopen", "a  \nb", "x &amp; y",
                     "[a][b]\n\n[b]: c", "- a\n    - deep", "a | b\n--- | ---\nc | d", "a\n+ b", "a\n1) b",
                     "a\n2. b", "a\n* b", "## t ##", "[github.com/lychnion/x](https://a.b/)"):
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


class Build(unittest.TestCase):
    """The whole script, with small source repositories and an empty site."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, b, "ROOT", b.ROOT)
        self.top = Path(tmp.name).resolve()
        b.ROOT = self.site = self.top / "site"
        self.redirects = {}
        self.help = {"01-first.md": ("# First\n\n## One\n\nHello.", "# はじめ\n\n## いち\n\nこんにちは。"),
                     "02-second.md": ("# Second\n\n## Two\n\nBye.", "# つぎ\n\n## に\n\nさようなら。")}
        for f in ("style.css", "favicon.svg", "favicon-32.png", "apple-touch-icon.png"):
            self.write(self.site / "assets" / f, "")
        for d in ("", "privacy/", "warnings/", "ja/", "ja/privacy/", "ja/warnings/"):
            self.write(self.site / d / "index.html", "<p>x</p>")

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self):
        repo = self.top / "app"
        if not repo.exists():
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
        for f in (repo / "help").rglob("*.md"):
            f.unlink()
        self.write(repo / "pubspec.yaml", "version: 1.2.3+4\n")
        self.write(repo / "node.md", "# Node\n\nText.")
        for name, texts in self.help.items():
            for lang, text in zip(("en", "ja"), texts):
                self.write(repo / "help" / lang / name, text)
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "add", "-A"], check=True)
        # 16:00 UTC is the next day in Japan.
        subprocess.run([*git, "commit", "-qm", "x", "--allow-empty"], check=True,
                       env={"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
                            "GIT_COMMITTER_DATE": "2026-01-01T16:00:00Z", "GIT_AUTHOR_DATE": "2026-01-01T16:00:00Z"})
        head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        self.write(self.site / "tools/docs.json", json.dumps({
            "sources": {"app": head}, "using": {"repo": "app", "folder": "help", "version_file": "pubspec.yaml"},
            "single": [{"slug": "hosting", "repo": "app", "path": "node.md", "version_file": "pubspec.yaml",
                        "product": "Node", "description": "d"}], "redirects": self.redirects}))

    def run_script(self, *args):
        argv, sys.argv = sys.argv, ["build_docs.py", *args]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                b.main()
        finally:
            sys.argv = argv

    def page(self, name):
        return (self.site / name / "index.html").read_text(encoding="utf-8")

    def test_pages(self):
        self.commit()
        self.run_script()
        self.run_script("--check")
        ja = self.page("ja/docs/using/first")
        self.assertIn('<h2 id="one">いち</h2>', ja)
        self.assertIn('hreflang="en" href="https://lychnion.com/docs/using/first/"', ja)
        self.assertIn('rel="next" href="../second/"', ja)
        self.assertNotIn('rel="prev"', ja)
        self.assertIn("リクニオン 1.2.3（2026年1月2日時点）", ja)
        self.assertNotIn("alternate", self.page("docs/hosting"))
        self.assertFalse((self.site / "ja/docs/hosting").exists())

    def test_check_finds_changes(self):
        self.commit()
        self.run_script()
        self.write(self.site / "docs/.DS_Store", "")
        self.run_script("--check")
        self.write(self.site / "docs/index.html", self.page("docs") + "x")
        with self.assertRaisesRegex(SystemExit, "out of date"):
            self.run_script("--check")

    def test_renamed_page_needs_a_redirect(self):
        self.commit()
        self.run_script()
        self.help["02-other.md"] = self.help.pop("02-second.md")
        self.commit()
        with self.assertRaisesRegex(SystemExit, "redirects"):
            self.run_script()
        self.assertIn("Bye.", self.page("docs/using/second"))
        self.redirects = {"using/second": "using/other"}
        self.commit()
        self.run_script()
        self.run_script("--check")
        self.assertIn("url=/docs/using/other/", self.page("docs/using/second"))
        self.assertIn("url=/ja/docs/using/other/", self.page("ja/docs/using/second"))

    def test_stale_files_are_deleted_and_not_linked(self):
        self.commit()
        self.run_script()
        self.write(self.site / "docs/old/x.txt", "")
        self.write(self.site / "index.html", '<a href="docs/old/x.txt">')
        with self.assertRaisesRegex(SystemExit, "leads nowhere"):
            self.run_script()
        self.write(self.site / "index.html", "")
        self.run_script()
        self.assertFalse((self.site / "docs/old").exists())
        self.assertTrue((self.site / "privacy/index.html").exists())

    def test_languages_must_match(self):
        self.help["01-first.md"] = (self.help["01-first.md"][0], "# はじめ\n\nなし")
        self.commit()
        with self.assertRaisesRegex(SystemExit, "headings differ"):
            self.run_script()


if __name__ == "__main__":
    unittest.main()
