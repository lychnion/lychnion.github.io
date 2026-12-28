#!/usr/bin/env python3
"""Builds the docs pages (docs/ and ja/docs/) from the source repositories.

    python3 -I tools/build_docs.py [--check] [--sources DIR]

The texts live in lychnion/lychnion and lychnion/lychnion-studio, not here.
tools/docs.json pins one commit of each; the pages say which version they
describe. The repositories are read with git from local clones in DIR
(default: the folder this repository is in), at the pinned commit, so what is
checked out there does not matter.

Needs only Python 3.9+ and git. The Markdown reader knows the few things the
sources use and stops at anything else, so nothing is shown wrongly without
notice. docs/ and ja/docs/ belong to this script: files it does not write are
deleted, but it stops before a page would go away without a redirect. The pages
link to the PDFs of tools/build_pdfs.py, so run that first. --check writes
nothing and fails if a page is out of date. Both also check every internal link and anchor of the whole site.
"""
import argparse
import datetime
import html
import json
import posixpath
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://lychnion.com"
OWNED = ("docs", "ja/docs")
JST = datetime.timezone(datetime.timedelta(hours=9))

TEXT = {
    "en": {
        "docs": "Docs",
        "lead": "How to use the Lychnion app, publish your own guides, and host them. "
                "Lychnion is in development, so these texts change with it.",
        "using": "Using the app",
        "using_lead": "For everyone with the app, including people who run a base.",
        "publishing": "Publishing",
        "hosting": "Hosting",
        "toc": "On this page",
        "prev": "Previous",
        "next": "Next",
        "crumbs": "You are here",
        "describes": "Describes {product} {version}, as of {date}.",
        "source": "Source text",
        "home": "Lychnion home",
        "dark": "Switch to dark mode",
        "light": "Switch to light mode",
        "footer": "In development · Contact:",
        "by": 'Lychnion is published by Karida G.K. <a href="https://karida.info/technology/software/">Our work with software and maps</a>',
        "warnings": "Warnings about publishers",
        "privacy": "Privacy policy",
        "sep": " ",
        "booklet": "{title}: booklet to print (PDF, A4)",
        "guide_pdf": "{title}: booklet to print (PDF, A4)",
        "sheet": "{title}: sheet to print (PDF, A4, 1 page)",
        "app": "Lychnion",
        "description": "How to use the Lychnion app, publish your own guides, and host them.",
        "topic_description": "Help for the Lychnion app: {topic}.",
    },
    "ja": {
        "docs": "ドキュメント",
        "lead": "リクニオンのアプリの使い方と、資料の発行・配信のしかたを説明します。"
                "リクニオンは開発中のため、内容はアプリに合わせて変わります。",
        "using": "アプリの使い方",
        "using_lead": "アプリを使うすべての方と、ベースを用意する方へ。",
        "publishing": "資料を発行する",
        "publishing_lead": "自分たちの情報をリクニオンで配りたい市町村や団体の方へ。",
        "hosting": "サーバーで配る",
        "hosting_lead": "資料と地図を配るサーバーを運用する方へ。",
        "english_only": "英語のみ",
        "toc": "このページの内容",
        "prev": "前へ",
        "next": "次へ",
        "crumbs": "現在の場所",
        "describes": "{product} {version}（{date}時点）の説明です。",
        "source": "元の文章",
        "home": "Lychnion ホーム",
        "dark": "ダークモードに切り替え",
        "light": "ライトモードに切り替え",
        "footer": "開発中 · 連絡先：",
        "by": 'リクニオンは、Karida合同会社が提供しています。<a href="https://karida.jp/technology/software/">ソフトウェアと地図のご案内</a>',
        "warnings": "発行元についての警告",
        "privacy": "プライバシーポリシー",
        "sep": "",
        "booklet": "「{title}」の印刷用 PDF（冊子、A4）",
        "guide_pdf": "「{title}」の印刷用 PDF（冊子、A4、英語のみ）",
        "sheet": "「{title}」の印刷用 PDF（A4、1 ページ）",
        "app": "リクニオン",
        "description": "リクニオンのアプリの使い方と、資料の発行・配信のしかた。",
        "topic_description": "リクニオンのヘルプ：{topic}",
    },
}


# --- Markdown -------------------------------------------------------------

class Unsupported(ValueError):
    pass


ITEM = re.compile(r"(-|\d+\.)( +)(?=\S)")
# Lines inside a paragraph that Markdown, or a person, could read as something else.
UNCLEAR = re.compile(r"(\s|>|\||[+*] |\d+[.)] |(-+|=+)\s*$|[\s|:-]*\|[\s|:-]*$)")
FENCE = re.compile(r"```(\w*)$")
# Things the sources do not use today. Stop instead of showing them raw.
UNKNOWN = re.compile(r"(>|\||\t|\* |\+ |~~~|\d+\) |(-{3,}|\*{3,}|_{3,}|={3,})\s*$|\[[^\]]+\]: |<[a-zA-Z/!])")


def blocks(lines):
    """[(kind, value)] of Markdown lines. Kinds: h (level, text), p text,
    code (language, text), ul/ol (start, loose, [blocks of each item])."""
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if m := FENCE.match(line):
            end = next((j for j in range(i + 1, len(lines)) if lines[j].rstrip() == "```"), None)
            if end is None:
                raise Unsupported(f"code block without an end: {line}")
            out.append(("code", (m[1], "\n".join(lines[i + 1:end]))))
            i = end + 1
        elif m := re.match(r"(#{1,6}) +(.+?)\s*$", line):
            if re.search(r"\s#+$", m[2]):
                raise Unsupported(f"not supported: {line}")
            out.append(("h", (len(m[1]), m[2])))
            i += 1
        elif ITEM.match(line):
            i = read_list(lines, i, out)
        elif line[0] == " " or line.startswith("```") or (UNKNOWN.match(line) and not re.match(r"<https?://", line)):
            raise Unsupported(f"not supported: {line}")
        else:
            start = i
            while i < len(lines) and lines[i].strip() and not (
                    i > start and (re.match(r"(- +\S|1\. +\S|```|#{1,6} )", lines[i]))):
                if i > start and UNCLEAR.match(lines[i]):
                    raise Unsupported(f"not supported: {lines[i]}")
                i += 1
            if any(l.endswith(("  ", "\\")) for l in lines[start:i - 1]):
                raise Unsupported(f"line break by hand: {lines[start]}")
            out.append(("p", "\n".join(l.strip() for l in lines[start:i])))
    return out


def read_list(lines, i, out):
    """Reads the list that starts at line i into out; returns the next line."""
    first = ITEM.match(lines[i])
    ordered = first[1] != "-"
    items, loose = [], False
    while i < len(lines):
        m = ITEM.match(lines[i])
        if not m or (m[1] != "-") != ordered:
            break
        width = m.end()
        item = [lines[i][width:]]
        i += 1
        while i < len(lines):
            if not lines[i].strip():
                item.append("")
            elif lines[i].startswith(" " * width):
                item.append(lines[i][width:])
            else:
                break
            i += 1
        if item[-1] and i < len(lines) and not re.match(r"(-|\d+\.) |#|```", lines[i]):
            raise Unsupported(f"indent this line as the list item above it: {lines[i]}")
        while item and not item[-1]:
            item.pop()
            if i < len(lines) and (n := ITEM.match(lines[i])) and (n[1] != "-") == ordered:
                loose = True
        content = blocks(item)
        # A blank line between two blocks of an item also makes the list loose.
        fenced = False
        for a, b in zip(item, item[1:]):
            fenced ^= a.startswith("```")
            if not a and not fenced and b and b[0] != " ":
                loose = True
        items.append(content)
    out.append(("ol" if ordered else "ul", (int(first[1][:-1]) if ordered else 1, loose, items)))
    return i


# The sources write these two without a scheme. Only ASCII, so Japanese text
# right after an address stays outside the link.
MAIL = re.compile(r"(?<![\w.+/@-])([a-z0-9.+-]+@lychnion\.com)(?![a-z0-9-])")
GITHUB = re.compile(r"(?<![\w./@-])(github\.com/lychnion/[A-Za-z0-9_./?=&#-]*[A-Za-z0-9_/-])")


def code_tag(text):
    japanese = len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", text))
    lang = ' lang="ja"' if japanese > len(re.findall("[A-Za-z]", text)) else ""
    return f"<code{lang}>{html.escape(text, quote=False)}</code>"


def inline(text, resolve):
    """HTML of one paragraph's text. resolve turns a link target into an href."""
    kept = []

    def keep(markup):
        kept.append(markup)
        return f"\0{len(kept) - 1}\0"

    def code(m):
        t = m[2].replace("\n", " ")
        if len(t) > 2 and t[0] == t[-1] == " " and t.strip():
            t = t[1:-1]
        return keep(code_tag(t))

    def link(label, target):
        return keep(f'<a href="{html.escape(resolve(target))}">') + label + keep("</a>")

    text = re.sub(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", code, text, flags=re.S)
    text = re.sub(r"<(https://[^\s<>]+)>", lambda m: link(m[1], m[1]), text)
    if m := re.search(r"!\[|\\|`|<[a-zA-Z/!]|&#?\w+;|~~", text):
        raise Unsupported(f"{m[0]!r} in: {text}")

    def named(m):
        if MAIL.search(m[1]) or GITHUB.search(m[1]):
            raise Unsupported(f"an address as the text of a link: {m[0]}")
        return link(m[1], m[2])

    text = re.sub(r"\[([^\[\]]+)\]\(([^()\s]+)\)", named, text)
    text = MAIL.sub(lambda m: link(m[1], "mailto:" + m[1]), text)
    text = GITHUB.sub(lambda m: link(m[1], "https://" + m[1]), text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text, flags=re.S)
    if m := re.search(r"\*|\]\(|(?<!\w)_\w|\w_(?!\w)", text):
        raise Unsupported(f"{m[0]!r} in: {text}")
    return re.sub(r"\0(\d+)\0", lambda m: kept[int(m[1])], text)


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", re.sub(r"['’`]", "", text.lower())).strip("-")
    if not s:
        raise Unsupported(f"no anchor for the heading: {text}")
    return s


def render(tree, resolve, ids):
    """HTML of blocks. ids: iterator with an anchor for each heading."""
    out = []
    for kind, v in tree:
        if kind == "h":
            out.append(f'<h{v[0]} id="{next(ids)}">{inline(v[1], resolve)}</h{v[0]}>')
        elif kind == "p":
            out.append(f"<p>{inline(v, resolve)}</p>")
        elif kind == "code":
            # tabindex: a block that scrolls sideways can be scrolled by keyboard
            out.append(f'<pre tabindex="0">{code_tag(v[1])}</pre>')
        else:
            start, loose, items = v
            attr = f' start="{start}"' if start != 1 else ""
            lis = []
            for item in items:
                if loose:
                    body = render(item, resolve, ids)
                else:
                    body = "\n".join(inline(b[1], resolve) if b[0] == "p" else render([b], resolve, ids)
                                     for b in item)
                lis.append(f"<li>{body}</li>")
            out.append(f"<{kind}{attr}>\n" + "\n".join(lis) + f"\n</{kind}>")
    return "\n".join(out)


# --- Sources --------------------------------------------------------------

class Source:
    """One repository at its pinned commit."""

    def __init__(self, repo, commit, folder):
        self.repo, self.commit, self.dir = repo, commit, folder / repo
        self.date = datetime.datetime.fromtimestamp(
            int(self.git("show", "-s", "--format=%ct", commit)), JST).date()

    def git(self, *args):
        run = subprocess.run(["git", "-C", str(self.dir), *args], capture_output=True)
        if run.returncode:
            sys.exit(f"{self.repo} at {self.commit[:7]}: {run.stderr.decode().strip()}\n"
                     f"Is the clone there and up to date? Try:\n"
                     f"  git -C {self.dir} fetch https://github.com/lychnion/{self.repo}.git main")
        return run.stdout

    def read_bytes(self, path):
        return self.git("show", f"{self.commit}:{path}")

    def read(self, path):
        return self.read_bytes(path).decode("utf-8")

    def names(self, folder):
        return self.git("ls-tree", "-z", "--name-only", f"{self.commit}:{folder}").decode("utf-8").strip("\0").split("\0")

    def version(self, path):
        m = re.search(r"^version:\s*([0-9.]+)", self.read(path), re.M)
        if not m:
            sys.exit(f"{self.repo}: no version in {path}")
        return m[1]

    def url(self, path):
        return f"https://github.com/lychnion/{self.repo}/blob/{self.commit}/{path}"

    def resolver(self, path):
        """Relative links in a source file go to that file on GitHub."""
        def resolve(target):
            if target.startswith("#") or re.match(r"(https://|mailto:)", target):
                return target
            if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*:|/", target):
                raise Unsupported(f"link target: {target}")
            return self.url(posixpath.normpath(posixpath.join(posixpath.dirname(path), target)))
        return resolve


def split_title(path, text):
    tree = blocks(text.split("\n"))
    if not tree or tree[0][0] != "h" or tree[0][1][0] != 1:
        sys.exit(f"{path}: must start with '# ' and a title")
    return tree[0][1][1], tree[1:]


def headings(tree):
    """All headings in reading order, also those inside lists."""
    for kind, v in tree:
        if kind == "h":
            yield v
        elif kind in ("ul", "ol"):
            for item in v[2]:
                yield from headings(item)


def anchors(path, tree):
    ids = [slug(t) for _, t in headings(tree)]
    if len(set(ids)) != len(ids):
        sys.exit(f"{path}: two headings give the same anchor")
    return ids


# --- Pages ----------------------------------------------------------------

def show_date(d, lang):
    if lang == "ja":
        return f"{d.year}年{d.month}月{d.day}日"
    return f"{d.day} {d:%B} {d.year}"


def shell(lang, url, title, description, body, other):
    """A whole page. url and other are site paths such as /docs/; other is the
    page the language button opens and whether it is the same page."""
    t = TEXT[lang]
    up = "../" * url.strip("/").count("/") + "../"
    home = up + ("ja/" if lang == "ja" else "")
    other_url, same = other
    en, ja = (url, other_url) if lang == "en" else (other_url, url)
    alternates = "".join(f'<link rel="alternate" hreflang="{h}" href="{SITE}{u}">\n'
                         for h, u in (("ja", ja), ("en", en), ("x-default", en))) if same else ""
    label = '<a class="lang" href="{}" hreflang="{}" lang="{}">{}</a>'.format(
        up + other_url.lstrip("/"), *(("ja", "ja", "日本語") if lang == "en" else ("en", "en", "English")))
    full, description = html.escape(f"{title} | Lychnion"), html.escape(description)
    return f"""<!doctype html>
<!-- Made by tools/build_docs.py. Change the source text, not this file. -->
<html lang="{lang}" class="docs">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{full}</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{SITE}{url}">
{alternates}<meta property="og:type" content="website">
<meta property="og:site_name" content="Lychnion">
<meta property="og:title" content="{full}">
<meta property="og:description" content="{description}">
<meta property="og:url" content="{SITE}{url}">
<meta property="og:image" content="{SITE}/assets/og-{lang}.png">
<meta property="og:locale" content="{'ja_JP' if lang == 'ja' else 'en_US'}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#FAF7F0" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#16233F" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml">
<link rel="icon" href="{up}assets/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{up}assets/apple-touch-icon.png">
<script>try{{var t=localStorage.getItem('theme');if(t==='light'||t==='dark')document.documentElement.dataset.theme=t}}catch(e){{}}</script>
<link rel="stylesheet" href="{up}assets/style.css">
<script src="{up}assets/visits.js" defer></script>
</head>
<body>

<header class="wrap top">
  <a class="brand" href="{home}" aria-label="{t['home']}">
    <svg class="mark" viewBox="0 0 64 64" width="36" height="36" aria-hidden="true"><path class="roof" d="M12 25 L32 10 L52 25"/><circle class="light" cx="32" cy="36" r="11"/><path class="pin" d="M26.5 51 H37.5 L32 59 Z"/></svg>
    Lychnion
  </a>
  <div class="actions">
    <button class="theme-toggle" type="button" data-label-dark="{t['dark']}" data-label-light="{t['light']}" aria-label="{t['dark']}">
      <svg class="moon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>
      <svg class="sun" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
    </button>
    {label}
  </div>
</header>

{body}

<footer>
  <div class="wrap">
    <span class="credit">Lychnion</span>
    <span>{t['footer']}{t['sep']}<a href="mailto:hello@lychnion.com">hello@lychnion.com</a> · <a href="{home}docs/">{t['docs']}</a> · <a href="{home}warnings/">{t['warnings']}</a> · <a href="{home}privacy/">{t['privacy']}</a></span>
    <span class="by">{t['by']}</span>
  </div>
</footer>

<script>
(function () {{
  var root = document.documentElement;
  var btn = document.querySelector('.theme-toggle');
  var mq = window.matchMedia('(prefers-color-scheme: dark)');
  function isDark() {{ return root.dataset.theme ? root.dataset.theme === 'dark' : mq.matches; }}
  function label() {{ btn.setAttribute('aria-label', isDark() ? btn.dataset.labelLight : btn.dataset.labelDark); }}
  btn.addEventListener('click', function () {{
    var next = isDark() ? 'light' : 'dark';
    root.dataset.theme = next;
    try {{ localStorage.setItem('theme', next); }} catch (e) {{}}
    label();
  }});
  mq.addEventListener('change', label);
  label();
}})();
</script>
</body>
</html>
"""


def redirect(lang, url, goal):
    """GitHub Pages cannot answer with a redirect, so a small page does it."""
    text = "このページは移動しました" if lang == "ja" else "This page has moved"
    return f"""<!doctype html>
<!-- Made by tools/build_docs.py from "redirects" in tools/docs.json. -->
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{text} | Lychnion</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{SITE}{goal}">
<meta http-equiv="refresh" content="0; url={goal}">
</head>
<body>
<p><a href="{goal}">{text}</a></p>
</body>
</html>
"""


def nav(lang, prefix, topics, singles, current):
    """The list of all docs pages. prefix: relative path to the docs start page."""
    t = TEXT[lang]

    def link(path, title, extra=""):
        here = ' aria-current="page"' if path == current else ""
        return f'<li><a href="{prefix}{path}"{here}>{html.escape(title)}</a>{extra}</li>'

    out = [f'<nav class="docs-nav" aria-label="{t["docs"]}">', f"<h2>{t['using']}</h2>", "<ul>"]
    out += [link(f"using/{name}/", topic[lang]) for name, topic in topics]
    out.append("</ul>")
    for s in singles:
        out += [f"<h2>{t[s['slug']]}</h2>", "<ul>", single_link(lang, prefix, s, current), "</ul>"]
    return "\n".join(out + ["</nav>"])


def single_link(lang, prefix, s, current=None):
    """The publisher and operator guides exist in English only."""
    title, here = html.escape(s["title"]), ' aria-current="page"' if current == s["slug"] + "/" else ""
    if lang == "en":
        return f'<li><a href="{prefix}{s["slug"]}/"{here}>{title}</a></li>'
    return (f'<li><a href="{prefix}../../docs/{s["slug"]}/" hreflang="en" lang="en">{title}</a> '
            f'<span class="tag">{TEXT[lang]["english_only"]}</span></li>')


def pdf_link(lang, page, name, text, title, only=""):
    """A link to a PDF of tools/build_pdfs.py. page: the site path the link is
    on. only: the PDF's language, if it is not the page's."""
    href = "../" * page.strip("/").count("/") + f"../pdf/{name}.pdf"
    hreflang = f' hreflang="{only}"' if only else ""
    return f'<p class="pdf"><a href="{href}"{hreflang}>{html.escape(TEXT[lang][text].format(title=title))}</a></p>\n'


def article(lang, path, title, tree, ids, resolve, about, navigation, section, note="", pager=""):
    t = TEXT[lang]
    up = "../" * path.count("/")
    ids = list(ids)
    top = [(i, text) for i, (level, text) in zip(ids, headings(tree)) if level == 2]
    toc = ""
    if len(top) > 3:
        toc = (f'<nav class="toc" aria-label="{t["toc"]}">\n<p>{t["toc"]}</p>\n<ul>\n'
               + "\n".join(f'<li><a href="#{i}">{inline(x, resolve)}</a></li>' for i, x in top)
               + "\n</ul>\n</nav>\n")
    return f"""<div class="wrap docs-layout">
<main class="doc">
<nav class="crumbs" aria-label="{t['crumbs']}"><a href="{up}">{t['docs']}</a> › {section}</nav>
<h1>{html.escape(title)}</h1>
{note}{toc}{render(tree, resolve, iter(ids))}
{pager}<p class="muted about">{about}</p>
</main>
{navigation}
</div>"""


def describes(lang, product, source, version_file):
    return TEXT[lang]["describes"].format(product=product, version=source.version(version_file),
                                          date=show_date(source.date, lang))


def about(lang, product, source, path, version_file):
    t = TEXT[lang]
    line = describes(lang, product, source, version_file)
    return f'{html.escape(line)}{t["sep"]}<a href="{source.url(path)}">{t["source"]} ({source.commit[:7]})</a>'


def load(folder):
    """The texts at their pinned commits, for the pages and the PDFs."""
    config = json.loads((ROOT / "tools/docs.json").read_text(encoding="utf-8"))
    sources = {r: Source(r, c, folder) for r, c in config["sources"].items()}

    singles = []
    for s in config["single"]:
        src = sources[s["repo"]]
        title, tree = split_title(s["path"], src.read(s["path"]))
        singles.append({**s, "title": s.get("title", title), "tree": tree, "source": src})

    using = config["using"]
    src, base = sources[using["repo"]], using["folder"]
    names = [n for n in src.names(f"{base}/en") if n.endswith(".md")]
    if names != [n for n in src.names(f"{base}/ja") if n.endswith(".md")]:
        sys.exit(f"{base}/en and {base}/ja must have the same files")
    topics = []
    for name in names:
        path = {lang: f"{base}/{lang}/{name}" for lang in TEXT}
        parsed = {lang: split_title(path[lang], src.read(path[lang])) for lang in TEXT}
        if [h[0] for h in headings(parsed["en"][1])] != [h[0] for h in headings(parsed["ja"][1])]:
            sys.exit(f"{name}: the headings differ between English and Japanese")
        # The number only sorts the files, so it stays out of the address.
        topics.append((re.sub(r"^\d+-|\.md$", "", name), {
            "path": path, "ids": anchors(path["en"], parsed["en"][1]),
            "tree": {lang: parsed[lang][1] for lang in TEXT},
            **{lang: parsed[lang][0] for lang in TEXT}}))
    if using.get("sheet") and using["sheet"]["topic"] not in dict(topics):
        sys.exit(f"tools/docs.json: the sheet's topic {using['sheet']['topic']} is not in {base}/")
    return {"using": {**using, "source": src}, "topics": topics, "singles": singles, "redirects": config["redirects"]}


def build(folder):
    """{site file: text} of all docs pages."""
    content = load(folder)
    using, topics, singles = content["using"], content["topics"], content["singles"]
    src, pages = using["source"], {}

    for lang, t in TEXT.items():
        root = "/ja/docs/" if lang == "ja" else "/docs/"
        twin = "/docs/" if lang == "ja" else "/ja/docs/"

        body = [f'<main class="wrap doc docs-start">\n<h1>{t["docs"]}</h1>\n<p class="lead">{t["lead"]}</p>',
                f'<h2 id="using">{t["using"]}</h2>\n<p>{t["using_lead"]}</p>\n<ul>']
        body += [f'<li><a href="using/{n}/">{html.escape(topic[lang])}</a></li>' for n, topic in topics]
        body.append("</ul>\n" + pdf_link(lang, root, f"user-guide-{lang}", "booklet", t["using"]))
        for s in singles:
            lead = s["description"] if lang == "en" else t[s["slug"] + "_lead"]
            body.append(f'<h2 id="{s["slug"]}">{t[s["slug"]]}</h2>\n<p>{html.escape(lead)}</p>\n'
                        f'<ul>\n{single_link(lang, "", s)}\n</ul>\n'
                        + pdf_link(lang, root, f"{s['slug']}-guide-en", "guide_pdf", s["title"], "" if lang == "en" else "en"))
        pages[root] = shell(lang, root, t["docs"], t["description"], "\n".join(body + ["</main>"]), (twin, True))

        for i, (name, topic) in enumerate(topics):
            path = f"using/{name}/"
            pager = "".join(
                f'<a class="{k}" rel="{k}" href="../{topics[j][0]}/"><span>{t[k]}</span>'
                f"{html.escape(topics[j][1][lang])}</a>\n"
                for k, j in (("prev", i - 1), ("next", i + 1)) if 0 <= j < len(topics))
            source = topic["path"][lang]
            sheet = using.get("sheet", {}).get("topic") == name
            pages[root + path] = shell(
                lang, root + path, topic[lang], t["topic_description"].format(topic=topic[lang]),
                article(lang, path, topic[lang], topic["tree"][lang], topic["ids"], src.resolver(source),
                        about(lang, t["app"], src, source, using["version_file"]),
                        nav(lang, "../../", topics, singles, path), t["using"],
                        note=pdf_link(lang, root + path, f"{name}-{lang}", "sheet", topic[lang]) if sheet else "",
                        pager=f'<div class="pager">\n{pager}</div>\n'),
                (twin + path, True))

    for s in singles:
        src, path = s["source"], s["slug"] + "/"
        pages["/docs/" + path] = shell(
            "en", "/docs/" + path, s["title"], s["description"],
            article("en", path, s["title"], s["tree"], anchors(s["path"], s["tree"]), src.resolver(s["path"]),
                    about("en", s["product"], src, s["path"], s["version_file"]),
                    nav("en", "../", topics, singles, path), TEXT["en"][s["slug"]],
                    note='<p class="note">This guide is in English only. '
                         '<span lang="ja">このサイトに日本語版はまだありません。</span></p>\n'
                         + pdf_link("en", "/docs/" + path, f"{s['slug']}-guide-en", "guide_pdf", s["title"])),
            ("/ja/docs/", False))
    real = set(pages)
    for old, new in content["redirects"].items():
        if not re.fullmatch(r"[a-z0-9-]+(/[a-z0-9-]+)*", old) or not re.fullmatch(r"([a-z0-9-]+(/[a-z0-9-]+)*)?", new):
            sys.exit(f"tools/docs.json: write redirects like using/first-steps, not {old!r}: {new!r}")
        both = old.startswith("using/")
        for lang, root in (("en", "/docs/"), ("ja", "/ja/docs/"))[:2 if both else 1]:
            url, goal = f"{root}{old}/", f"{root}{new}/" if new else root
            if url in real:
                sys.exit(f"tools/docs.json: {url} is a page, so it cannot be a redirect")
            if goal not in real:
                sys.exit(f"tools/docs.json: the redirect from {url} goes to {goal}, which is not a page. "
                         "Point it straight at a page that is there now")
            pages[url] = redirect(lang, url, goal)
    return {url.strip("/") + "/index.html": text for url, text in pages.items()}


# --- Links ----------------------------------------------------------------

class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids, self.targets = set(), []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            if a["id"] in self.ids:
                self.targets.append(("duplicate id", a["id"]))
            self.ids.add(a["id"])
        self.targets += [(k, a[k]) for k in ("href", "src") if a.get(k) is not None]


def broken_links(site, going=()):
    """Problems in the internal links of {file: text}. going: files that this
    run deletes, so a link must not lead to them."""
    parsed = {f: Links(text) for f, text in site.items()}
    problems = []
    for file, page in parsed.items():
        for kind, target in page.targets:
            if kind == "duplicate id":
                problems.append(f"{file}: id {target} is there twice")
                continue
            if target.startswith(SITE):
                target = target[len(SITE):] or "/"
            url = urlsplit(target)
            if url.scheme or url.netloc:
                continue
            path = unquote(url.path)
            goal = file if not path else posixpath.normpath(posixpath.join("/" + posixpath.dirname(file), path)).lstrip("/")
            if path and (path.endswith("/") or posixpath.basename(path) in (".", "..")):
                goal = posixpath.join(goal, "index.html")
            if goal not in parsed and (goal in going or not (ROOT / goal).is_file()):
                problems.append(f"{file}: {target} leads nowhere")
            elif goal in parsed and url.fragment and unquote(url.fragment) not in parsed[goal].ids:
                problems.append(f"{file}: {target} has no such anchor")
    return problems


def main():
    p = argparse.ArgumentParser(description="Builds docs/ and ja/docs/.")
    p.add_argument("--check", action="store_true", help="write nothing, fail if a page is out of date")
    p.add_argument("--sources", type=Path, default=ROOT.parent, help="folder with the clones")
    args = p.parse_args()
    try:
        pages = build(args.sources)
    except Unsupported as e:
        sys.exit(f"Markdown this script does not know. {e}")

    old = {f.relative_to(ROOT).as_posix(): f for d in OWNED for f in (ROOT / d).rglob("*")
           if f.is_file() and f.name[0] != "."}
    hand = {f.relative_to(ROOT).as_posix(): f.read_text(encoding="utf-8") for f in ROOT.rglob("*.html")
            if f.relative_to(ROOT).parts[0][0] != "." and f.relative_to(ROOT).parts[0] != "tools"}
    site = {**{f: text for f, text in hand.items() if f not in old}, **pages}
    stale = [n for n in old if n not in pages]
    if problems := broken_links(site, stale):
        sys.exit("\n".join(problems))

    # A published address is a promise. Nothing is written until it is kept.
    if gone := sorted(n for n in stale if n.endswith("index.html")):
        sys.exit("These pages would go away. Add them to \"redirects\" in tools/docs.json, "
                 "or delete them by hand if they were never published:\n" + "\n".join(gone))
    for name in sorted(n for n in old if n in pages):
        for i in sorted(Links(hand[name]).ids - Links(pages[name]).ids):
            print(f"anchor gone, links to it now open the top of the page: {name}#{i}")
    changed = [n for n, text in pages.items() if n not in old or old[n].read_bytes() != text.encode("utf-8")]
    if args.check:
        if stale or changed:
            sys.exit("out of date, run tools/build_docs.py: " + ", ".join(sorted(stale + changed)))
        print(f"{len(pages)} pages up to date, all internal links work")
        return
    for name in stale:
        old[name].unlink()
        folder = old[name].parent
        while folder != ROOT and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    for name in changed:
        (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / name).write_bytes(pages[name].encode("utf-8"))
    print(f"{len(pages)} pages, {len(changed)} written, {len(stale)} deleted; all internal links work")


if __name__ == "__main__":
    main()
