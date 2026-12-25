"""Tests of tools/build_pdfs.py, without Chrome. Run: python3 tools/test_build_pdfs.py"""
import contextlib
import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_pdfs as p  # noqa: E402
import test_build_docs as t  # noqa: E402


def pdf(anchors, font="AAAAAA+BIZUDPGothic"):
    """The parts of a PDF the script reads. anchors: {name: page number}."""
    pages = max(anchors.values(), default=1)
    kids = " ".join(f"{10 + i} 0 R" for i in range(1, pages + 1))
    dests = "".join(f"/{a} [{10 + n} 0 R /XYZ 0 800 0]\n" for a, n in anchors.items())
    return "\n".join(["%PDF-1.4", f"1 0 obj\n<</Type /Pages /Kids [2 0 R]>>\nendobj",
                      f"2 0 obj\n<</Type /Pages /Parent 1 0 R /Kids [{kids}]>>\nendobj",
                      *(f"{10 + i} 0 obj\n<</Type /Page /Parent 2 0 R>>\nendobj" for i in range(1, pages + 1)),
                      f"3 0 obj\n<<{dests}>>\nendobj", f"4 0 obj\n<</FontName /{font}>>\nendobj"]).encode()


class Print(unittest.TestCase):
    def test_addresses_are_shown_once(self):
        self.assertIn('(https://a.b/c?x&amp;y)', p.for_print('<a href="https://a.b/c?x&amp;y">text</a>'))
        for shown in ('<a href="mailto:a@b.c">a@b.c</a>', '<a href="https://a.b/c">a.b/c</a>', '<a href="#x">text</a>'):
            self.assertEqual(p.for_print(shown), shown)

    def test_long_commit_is_shortened(self):
        self.assertIn(f"/blob/{'a' * 7}/x.md)", p.for_print('<a href="https://github.com/o/r/blob/%s/x.md">x</a>' % ("a" * 40)))

    def test_commands_can_be_typed(self):
        out = p.for_print('<code id="a_b">x_y --no-run &lt;id&gt;</code> a_b')
        self.assertIn('<code id="a_b">x<span class="line">_</span>y <span class="word">--no-run</span>', out)
        self.assertEqual(re.sub("<[^>]+>", "", out), "x_y --no-run &lt;id&gt; a_b")
        self.assertNotIn("word", p.for_print(f"<code>https://{'a-' * 40}</code>"))

    def test_lines_of_a_command_are_told_apart(self):
        out = p.for_print('<pre tabindex="0"><code>a --b\n\n  c</code></pre>')
        self.assertEqual(out, '<pre tabindex="0"><code><span class="row">a <span class="word">--b</span></span>'
                              '<span class="row"></span><span class="row">  c</span></code></pre>')

    def test_joined_lines_become_one(self):
        out = p.for_print('<pre tabindex="0"><code>a \\\n  b \\\n  c\nd</code></pre>')
        self.assertIn('<span class="row">a b c</span><span class="row">d</span>', out)
        self.assertNotIn("typing", out)

    def test_long_commands_say_how_to_type_them(self):
        out = p.for_print(f'<pre tabindex="0"><code>{"ab " * 30}</code></pre>', "ja")
        self.assertTrue(out.endswith(f'</code></pre>\n<p class="typing">{p.TEXT["ja"]["typing"]}</p>'))

    def test_page_numbers_go_through_nested_page_lists(self):
        self.assertEqual(p.page_numbers(pdf({"a": 1, "b-c": 3})), {"a": 1, "b-c": 3})


class Booklets(unittest.TestCase):
    """The whole script, with the small site of test_build_docs."""
    write, commit = t.Build.write, t.Build.commit

    def setUp(self):
        t.Build.setUp(self)
        for f in (self.site / "pdf").iterdir():
            f.unlink()
        self.commit()
        for f in p.FONTS.values():
            self.write(self.top / "app" / f, "font")
        self.commit()
        self.printed = []

    def run_script(self, *args, font="AAAAAA+BIZUDPGothic"):
        def fake(name, text, tmp):
            self.printed.append((name, text))
            ids = re.findall(r'<section class="chapter">\n<h1 id="([^"]+)"', text) + re.findall(r'<h2 id="([^"]+)"', text)
            return pdf({i: 2 + n for n, i in enumerate(ids)}, font)

        with mock.patch.object(p, "print_pdf", fake), mock.patch.object(sys, "argv", ["build_pdfs.py", *args]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            p.main()
        return out.getvalue()

    def test_prints_only_what_changed(self):
        with self.assertRaisesRegex(SystemExit, "out of date"):
            self.run_script("--check")
        self.assertEqual(self.printed, [])
        self.run_script()
        self.assertEqual({n for n, _ in self.printed}, {"user-guide-en.pdf", "user-guide-ja.pdf", "hosting-guide-en.pdf"})
        self.run_script("--check")
        self.printed.clear()
        self.assertIn("nothing to print", self.run_script())
        self.help["01-first.md"] = (self.help["01-first.md"][0], "# はじめ\n\n## いち\n\n新しい。")
        self.commit()
        self.run_script()
        self.assertEqual({n for n, _ in self.printed}, {"user-guide-ja.pdf"})

    def test_contents_get_page_numbers(self):
        self.run_script()
        last = [text for n, text in self.printed if n == "user-guide-en.pdf"][-1]
        self.assertIn('<a href="#second"><span>Second</span><span class="number">3</span></a>', last)

    def test_sheet_is_copied_and_linked_not_printed(self):
        self.sheet = {"sheet": {"topic": "second", "file": "sheet-{lang}.pdf"}}
        for lang in ("en", "ja"):
            self.write(self.top / f"app/sheet-{lang}.pdf", f"sheet {lang}")
        self.commit()
        self.run_script()
        self.assertEqual((self.site / "pdf/second-ja.pdf").read_text(), "sheet ja")
        text = dict(self.printed)["user-guide-en.pdf"]
        self.assertNotIn("Bye.", text)
        self.assertIn("https://lychnion.com/pdf/second-en.pdf", text)
        t.Build.run_script(self)
        self.assertIn('href="../../../../pdf/second-ja.pdf"', t.Build.page(self, "ja/docs/using/second"))
        self.write(self.site / "pdf/second-en.pdf", "old")
        with self.assertRaisesRegex(SystemExit, "second-en.pdf"):
            self.run_script("--check")
        self.sheet["sheet"]["topic"] = "gone"
        self.commit()
        with self.assertRaisesRegex(SystemExit, "gone is not in"):
            self.run_script()

    def test_page_numbers_that_do_not_settle_stop(self):
        count = iter(range(2, 99))
        with mock.patch.object(p, "page_numbers", lambda data: dict.fromkeys(("first", "second", "hosting"), next(count))):
            with self.assertRaisesRegex(SystemExit, "do not settle"):
                self.run_script()

    def test_failing_chrome_stops(self):
        for path, message in (("/usr/bin/false", "wrote no PDF"), ("/no/chrome", "is not a file")):
            with self.subTest(path), mock.patch.dict("os.environ", {"CHROME": path}), \
                    self.assertRaisesRegex(SystemExit, message):
                p.print_pdf("x.pdf", "x", self.top)

    def test_missing_character_stops(self):
        with self.assertRaisesRegex(SystemExit, "Lucida"):
            self.run_script(font="AAAAAA+LucidaGrande")

    def test_unknown_file_stops(self):
        self.write(self.site / "pdf/mine.pdf", "x")
        with self.assertRaisesRegex(SystemExit, "mine.pdf"):
            self.run_script()
        self.assertTrue((self.site / "pdf/mine.pdf").exists())
        (self.site / "pdf/mine.pdf").unlink()
        (self.site / "pdf/folder").mkdir()
        with self.assertRaisesRegex(SystemExit, "folder"):
            self.run_script()


if __name__ == "__main__":
    unittest.main()
