#!/usr/bin/env python3
"""Prints the guides as PDF booklets (pdf/), from the same texts as the pages.

    python3 -I tools/build_pdfs.py [--check] [--sources DIR]

Run this before tools/build_docs.py, whose pages link to the PDFs. Both read
the commits pinned in tools/docs.json.

A4, large type, page numbers. Each topic starts on a new page, so one topic
can be printed alone. The base setup sheet is not in the booklet: it is one page
of its own, made in lychnion/lychnion (tool/build_base_sheet.py), and copied
from there as it is.

Google Chrome or Chromium prints the pages, so nothing has to be installed.
Set CHROME to its path if it is not found. The font is the app's own (BIZ
UDPGothic, SIL OFL 1.1, free to embed). Stops when a character is not in it.

Each PDF ends with a comment holding a hash of what it was made from, so only
changed PDFs are printed again, and --check, which writes nothing and needs no
Chrome, can tell when one is out of date.
"""
import argparse
import hashlib
import html
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_docs as docs  # noqa: E402

CHROME = ["--headless", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer", "--generate-pdf-document-outline"]
MARK = b"%lychnion-pdf-source "
FONTS = {400: "assets/fonts/BIZUDPGothic-Regular.ttf", 700: "assets/fonts/BIZUDPGothic-Bold.ttf"}

TEXT = {
    "en": {"contents": "Contents", "online": "Newest version:", "sheet": "On its own page:",
           "typing": "A line that starts further right belongs to the line above: "
                     "type them as one line, with a space between them.",
           "page": '"Page " counter(page) " of " counter(pages)'},
    "ja": {"contents": "目次", "online": "最新版：", "sheet": "別の 1 ページの PDF：",
           "typing": "右にずれて始まる行は、上の行の続きです。間に空白を入れて、1 行で入力してください。",
           "page": 'counter(page) " / " counter(pages) " ページ"'},
}

CSS = """
@font-face { font-family: Guide; font-weight: 400; src: url("%(regular)s"); }
@font-face { font-family: Guide; font-weight: 700; src: url("%(bold)s"); }
@page { size: A4; margin: 18mm 20mm 20mm;
  @bottom-left { content: "%(title)s"; font: 9pt Guide; color: #444; }
  @bottom-right { content: %(page)s; font: 9pt Guide; color: #444; } }
@page :first { @bottom-left { content: none; } @bottom-right { content: none; } }
* { box-sizing: border-box; }
body { margin: 0; color: #000; background: #fff; font: 400 %(size)s Guide; line-break: strict; overflow-wrap: break-word; }
h1, h2, h3 { line-height: 1.35; break-after: avoid; white-space: pre-wrap; }
h1 { margin: 0 0 6mm; font-size: 19pt; }
h2 { margin: 6.5mm 0 1.5mm; font-size: 13.5pt; }
h3 { margin: 6mm 0 1mm; font-size: 12.5pt; }
p { margin: 0 0 3mm; orphans: 3; widows: 3; }
ul, ol { margin: 0 0 3mm; padding-left: 7mm; }
li { margin-bottom: 1.5mm; orphans: 2; widows: 2; }
li > p:last-child, li > ul:last-child, li > ol:last-child, li > pre:last-child { margin-bottom: 0; }
a { color: #000; text-decoration-thickness: .2mm; text-underline-offset: .6mm; }
code, pre { font-family: Guide; }
code { padding: 0 .8mm; background: #eee; overflow-wrap: anywhere; }
pre { margin: 0 0 3mm; padding: 3mm 4mm; border: .3mm solid #888; font-size: .77em; line-height: 1.5;
      white-space: pre-wrap; overflow-wrap: anywhere; break-inside: avoid; }
p:has(+ pre, + ul, + ol), pre:has(+ .typing) { break-after: avoid; }
pre:has(+ .typing) { margin-bottom: 1mm; }
.typing { font-size: .8em; }
.word { white-space: nowrap; }
pre .row { display: block; min-height: 1.5em; padding-left: 10mm; text-indent: -10mm; }
.line { padding: 0 .06em; border-bottom: .25mm solid; }
pre code { padding: 0; background: none; }
.url { overflow-wrap: anywhere; font-size: .88em; }
.chapter { break-before: page; }
.cover svg { display: block; width: 26mm; height: 26mm; margin: 6mm 0 8mm -3mm; }
.cover .title { margin-bottom: 4mm; font-size: 28pt; font-weight: 700; line-height: 1.35; }
.cover p { margin-bottom: 1mm; font-size: 11pt; }
.cover h2 { margin-top: 14mm; }
.toc { list-style: none; padding: 0; }
.toc a { display: flex; align-items: baseline; gap: 2mm; text-decoration: none; }
.toc a::before { content: ""; order: 1; flex: 1; border-bottom: .3mm dotted #888; }
.toc .number { order: 2; }
"""
# Size and line height: read at arm's length, also from a black-and-white printer.
SIZES = {"ja": "12pt/1.65", "en": "12pt/1.55"}

LOGO = ('<svg viewBox="0 0 64 64" aria-hidden="true"><path d="M12 25 L32 10 L52 25" fill="none" stroke="#16233F" '
        'stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="32" cy="36" r="11" fill="#F2B544" '
        'stroke="#16233F" stroke-width="2.6"/><path d="M26.5 51 H37.5 L32 59 Z" fill="#16233F"/></svg>')
# The menu button: not in the font.
DOTS = ('<svg width=".5em" height="1em" viewBox="0 0 8 16" role="img" aria-label="⋮" style="vertical-align:-.15em">'
        '<circle cx="4" cy="3" r="1.6"/><circle cx="4" cy="8" r="1.6"/><circle cx="4" cy="13" r="1.6"/></svg>')


# The sign for an unreadable character, shown as an example: not in the font either.
UNREADABLE = ('<svg width="1em" height="1em" viewBox="0 0 16 16" role="img" aria-label="U+FFFD" style="vertical-align:-.15em">'
              '<path d="M8 0 16 8 8 16 0 8Z"/><path d="M6 6.4a2 2 0 1 1 2.6 2Q8 8.7 8 10" fill="none" stroke="#fff" '
              'stroke-width="1.4"/><circle cx="8" cy="12" r=".9" fill="#fff"/></svg>')


def for_print(markup, lang="en"):
    """Paper has no links: adds the address where the text does not show it.
    And commands are typed from it: the font's own underscore is hardly visible,
    options and addresses must not break after a hyphen, and it must show where a
    long line goes on (.row). Lines joined with a backslash become one, so that
    there is only one kind of continued line."""
    def link(m):
        url, text = html.unescape(m[1]), html.unescape(re.sub("<[^>]+>", "", m[2]))
        shown = re.sub("^(https://|mailto:)", "", url)
        # GitHub also finds a commit by the start of its name.
        url = re.sub(r"(/blob/[0-9a-f]{7})[0-9a-f]{33}/", r"\1/", url)
        return m[0] if shown in text else f'{m[0]} <span class="url">({html.escape(url)})</span>'

    def word(m):
        # The longest that fits on a line of a command box.
        return f'<span class="word">{m[0]}</span>' if len(html.unescape(m[0])) <= 80 else m[0]

    def code(m):
        def words(text):
            return re.sub(r"[^\s<>]*(?:-|://)[^\s<>]*", word, text)

        if not m[1].startswith("<pre"):
            return m[1] + words(m[2]) + m[3]
        lines = re.sub(r" *\\\n *", " ", m[2]).split("\n")
        rows = "".join(f'<span class="row">{words(line)}</span>' for line in lines)
        # Lines that may not fit; in a list there is less room.
        long = any(len(html.unescape(line)) > 75 for line in lines)
        return m[1] + rows + m[3] + (f'\n<p class="typing">{TEXT[lang]["typing"]}</p>' if long else "")

    markup = re.sub(r'<a href="((?:https:|mailto:)[^"]*)">(.*?)</a>', link, markup, flags=re.S)
    markup = re.sub(r"((?:<pre[^>]*>)?<code[^>]*>)(.*?)(</code>(?:</pre>)?)", code, markup, flags=re.S)
    markup = re.sub(r"(?:^|(?<=>))[^<]+", lambda m: m[0].replace("_", '<span class="line">_</span>'), markup)
    return markup.replace("⋮", DOTS).replace("\ufffd", UNREADABLE)


def chapter(lang, source, path, key, title, tree, ids):
    """One topic. key makes its anchors unique in the booklet."""
    resolve = source.resolver(path)
    body = docs.render(tree, lambda t: f"#{key}--{t[1:]}" if t[0] == "#" else resolve(t), iter(f"{key}--{i}" for i in ids))
    return f'<section class="chapter">\n<h1 id="{key}">{for_print(html.escape(title))}</h1>\n{for_print(body, lang)}\n</section>\n'


def booklet(lang, title, version, contents, chapters, note=""):
    """HTML of a booklet. contents: [(anchor, text)], note: HTML below them. The
    page numbers are filled in by build(), once the first print shows them."""
    toc = "\n".join(f'<li><a href="#{i}"><span>{t}</span><span class="number">{{page {i}}}</span></a></li>'
                    for i, t in contents)
    t, home = TEXT[lang], docs.SITE + ("/ja/docs/" if lang == "ja" else "/docs/")
    css = CSS % {"regular": "{font 400}", "bold": "{font 700}", "size": SIZES[lang], "page": t["page"],
                 "title": f"Lychnion · {title}".replace("\\", "").replace('"', "")}
    return (f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><title>{html.escape(title)} | Lychnion</title>'
            f"<style>{css}</style><body>\n<section class=\"cover\">{LOGO}\n<p class=\"title\">{for_print(html.escape(title))}</p>\n"
            f"<p>{html.escape(version)}</p>\n<p>{t['online']} {home}</p>\n<h2>{t['contents']}</h2>\n"
            f'<ul class="toc">\n{toc}\n</ul>\n{note}</section>\n{"".join(chapters)}</body></html>')


def booklets(content):
    """{file name: HTML} of all booklets."""
    out, sheet = {}, content["using"].get("sheet", {}).get("topic")
    topics = [(name, topic) for name, topic in content["topics"] if name != sheet]
    for lang in docs.TEXT:
        t, src = docs.TEXT[lang], content["using"]["source"]
        url = f"{docs.SITE}/pdf/{sheet}-{lang}.pdf"
        note = "".join(f'<p>{html.escape(topic[lang])}<br>{TEXT[lang]["sheet"]} <a href="{url}">{url}</a></p>\n'
                       for name, topic in content["topics"] if name == sheet)
        chapters = [chapter(lang, src, topic["path"][lang], name, topic[lang], topic["tree"][lang], topic["ids"])
                    for name, topic in topics]
        out[f"user-guide-{lang}.pdf"] = booklet(
            lang, t["using"], docs.describes(lang, t["app"], src, content["using"]["version_file"]),
            [(name, html.escape(topic[lang])) for name, topic in topics], chapters, note)
    for s in content["singles"]:
        ids = docs.anchors(s["path"], s["tree"])
        contents = [(f"{s['slug']}--{i}", docs.inline(text, lambda x: x))
                    for i, (level, text) in zip(ids, docs.headings(s["tree"])) if level == 2]
        out[f"{s['slug']}-guide-en.pdf"] = booklet(
            "en", s["title"], docs.describes("en", s["product"], s["source"], s["version_file"]), contents,
            [chapter("en", s["source"], s["path"], s["slug"], s["title"], s["tree"], ids)])
    return out


# --- Printing -------------------------------------------------------------

def chrome():
    if path := os.environ.get("CHROME"):
        return path if Path(path).is_file() else sys.exit(f"CHROME={path} is not a file")
    names = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
    for c in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              *map(shutil.which, names)):
        if c and Path(c).is_file():
            return c
    sys.exit("Google Chrome or Chromium not found: set CHROME to its path")


def print_pdf(name, text, tmp):
    page, pdf = tmp / "guide.html", tmp / "guide.pdf"
    page.write_text(text, encoding="utf-8")
    pdf.unlink(missing_ok=True)
    try:
        run = subprocess.run(
            [chrome(), *CHROME, f"--user-data-dir={tmp}/profile", f"--print-to-pdf={pdf}", page.as_uri()],
            capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        sys.exit(f"{name}: Chrome did not finish in 2 minutes")
    if run.returncode or not pdf.exists():
        sys.exit(f"{name}: Chrome wrote no PDF (exit {run.returncode}):\n{run.stderr[-2000:]}")
    return pdf.read_bytes()


def page_numbers(data):
    """{anchor: page number} from the PDF's list of link targets."""
    objects = {int(n): body for n, body in re.findall(rb"(?:^|\n)(\d+) 0 obj\s*(.*?)\s*endobj", data, re.S)}

    def pages(n):
        kids = re.search(rb"/Kids\s*\[(.*?)\]", objects[n], re.S)
        return [p for k in re.findall(rb"(\d+) 0 R", kids[1]) for p in pages(int(k))] if kids else [n]

    root = next(n for n, body in objects.items() if re.search(rb"/Type\s*/Pages\b", body) and b"/Parent" not in body)
    number = {n: i for i, n in enumerate(pages(root), 1)}
    return {a.decode(): number[int(n)]
            for a, n in re.findall(rb"/([\w-]+)\s*\[\s*(\d+) 0 R\s*/XYZ", data) if int(n) in number}


def build(name, text, fonts, tmp):
    for weight, path in fonts.items():
        text = text.replace(f"{{font {weight}}}", path.as_uri())
    wanted = re.findall(r"\{page ([\w-]+)\}", text)
    numbers = {}
    # Numbers can move the text, so print until they are right.
    for _ in range(4):
        data = print_pdf(name, re.sub(r"\{page ([\w-]+)\}", lambda m: str(numbers.get(m[1], 88)), text), tmp)
        found = page_numbers(data)
        if missing := [w for w in wanted if w not in found]:
            sys.exit(f"{name}: no page number for {', '.join(missing)}")
        if numbers == (numbers := {w: found[w] for w in wanted}):
            break
    else:
        sys.exit(f"{name}: the page numbers do not settle")
    if other := {f.decode() for f in re.findall(rb"/FontName\s*/([^\s/<>]+)", data) if b"BIZUDPGothic" not in f}:
        sys.exit(f"{name}: also embeds {', '.join(sorted(other))}: a character is missing in the guide's font")
    return data, len(re.findall(rb"/Type\s*/Page\b", data))


def main():
    p = argparse.ArgumentParser(description="Prints the guides to pdf/.")
    p.add_argument("--check", action="store_true", help="write nothing, fail if a PDF is out of date")
    p.add_argument("--sources", type=Path, default=docs.ROOT.parent, help="folder with the clones")
    args = p.parse_args()
    folder = docs.ROOT / "pdf"
    try:
        content = docs.load(args.sources)
        texts = booklets(content)
    except docs.Unsupported as e:
        sys.exit(f"Markdown this script does not know. {e}")
    app = content["using"]["source"]
    sheet = content["using"].get("sheet")
    sheets = {f"{sheet['topic']}-{lang}.pdf": app.read_bytes(sheet["file"].format(lang=lang))
              for lang in docs.TEXT} if sheet else {}
    fonts = {w: app.read_bytes(path) for w, path in FONTS.items()}
    how = " ".join(CHROME) + inspect.getsource(build) + inspect.getsource(print_pdf)
    same = how.encode("utf-8") + b"".join(hashlib.sha256(fonts[w]).digest() for w in fonts)
    marks = {n: MARK + hashlib.sha256(same + t.encode("utf-8")).hexdigest().encode() + b"\n" for n, t in texts.items()}

    old = {f.name: f.read_bytes() if f.is_file() else b"" for f in folder.glob("*") if f.name[0] != "."}
    changed = [n for n in texts if not old.get(n, b"").endswith(marks[n])]
    changed_sheets = [n for n, data in sheets.items() if old.get(n) != data]
    unknown = sorted(set(old) - set(texts) - set(sheets))
    if unknown:
        sys.exit(f"not made by this script, move or delete them by hand: {', '.join(unknown)}")
    if args.check:
        if changed or changed_sheets:
            sys.exit("out of date, run tools/build_pdfs.py: " + ", ".join(changed + changed_sheets))
        print(f"{len(texts) + len(sheets)} PDFs up to date")
        return
    if not changed and not changed_sheets:
        print(f"{len(texts) + len(sheets)} PDFs, nothing to print")
        return
    folder.mkdir(exist_ok=True)
    for n in changed_sheets:
        (folder / n).write_bytes(sheets[n])
        print(f"copied pdf/{n}")
    tmp = Path(tempfile.mkdtemp())
    try:
        paths = {w: tmp / f"{w}.ttf" for w in fonts}
        for w, path in paths.items():
            path.write_bytes(fonts[w])
        for n in changed:
            data, count = build(n, texts[n], paths, tmp)
            data = data.rstrip() + b"\n" + marks[n]
            (folder / n).write_bytes(data)
            print(f"printed pdf/{n}: {count} pages, {len(data) // 1024} KB")
    finally:
        # Chrome can still be writing to its profile for a moment.
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
