# lychnion-site

The website of Lychnion (リクニオン), in English (`index.html`, the default) and Japanese (`ja/`).
Plain static files: what is on `main` is what is online. Served by GitHub Pages at https://lychnion.com (custom domain set by the `CNAME` file).

- `assets/style.css`: shared styles, light and dark mode follow the system setting.
- `assets/og-ja.png`, `assets/og-en.png`: share images, made from `tools/og.html` with `tools/render-og.sh`.
- `assets/visits.js`: counts visits, see below.
- Local preview: `python3 -m http.server 8765`

## Counting visits

`assets/visits.js` counts visits and clicks on the contact address with Karida's own [Plausible](https://plausible.io), website `lychnion.com`: no cookies, nothing stored in the browser, and no script from another server. Only `lychnion.com` counts, not local previews. Every page needs the `<script>` line after the stylesheet; `tools/build_docs.py` adds it to the docs. When what is counted changes, change the section "This website" of both privacy pages too.

## Docs

`docs/` and `ja/docs/` are made by `tools/build_docs.py`. Do not edit them: the texts live in the source repositories, next to what they describe.

| Section | Source | Languages |
|---|---|---|
| Using the app (`docs/using/`) | [lychnion `help/`](https://github.com/lychnion/lychnion/tree/main/help) | English, Japanese |
| Publishing (`docs/publishing/`) | [lychnion-studio `docs/publishing.md`](https://github.com/lychnion/lychnion-studio/blob/main/docs/publishing.md) | English |
| Hosting (`docs/hosting/`) | [lychnion `packages/lychnion_node/README.md`](https://github.com/lychnion/lychnion/blob/main/packages/lychnion_node/README.md) | English |

`tools/docs.json` pins one commit of each source repository, and each page says which version it describes.

**Bring the docs up to date**

1. Fetch `main` in the clones of `lychnion` and `lychnion-studio`, which must be next to this repository (or pass `--sources DIR`).
2. Put the new commits into `tools/docs.json`. Run `python3 -I tools/build_pdfs.py`, then `python3 -I tools/build_docs.py`. They need Python 3.9 or newer and git, and the first also Google Chrome or Chromium. They stop at Markdown they do not know and at broken internal links.
3. Page addresses come from the file names in `help/`. If a file got a new name, the script stops until you add the old address to `redirects` in `tools/docs.json`, for example `"using/old-name": "using/new-name"`. It counts for both languages. Point older redirects straight at the new page too; `""` is the docs start page. Anchors come from the English headings; the script names the ones that are gone.
4. Run `python3 tools/test_build_docs.py` and `python3 tools/test_build_pdfs.py`, look at the changed pages and PDFs, and open a pull request with the commits, the pages and the PDFs together.

With `--check`, both scripts change nothing and fail if a page or a PDF does not match its source.

`pdf/` holds the same texts for printing, made by `tools/build_pdfs.py`: A4 booklets in which each topic starts on a new page, and the one-page base setup sheet, copied from `lychnion` as it is. Only PDFs whose text or layout changed are printed again. Do not rename the files: people may have linked to them.

## Warnings about publishers

`ja/warnings/` and `warnings/` list public warnings about harmful publishers. When to warn, and what to check first: [abuse-response.md](https://github.com/lychnion/lychnion/blob/main/docs/abuse-response.md). A wrong accusation does harm too.

**Add a warning**

1. Open the public GitHub issue in `lychnion/lychnion` first. The warning links to it.
2. Take the full key from the publisher's link (the text after `key=`, up to the next `&`; 43 characters without `=`). Its code is the first 8 characters. Add the publisher on a test device and check that Settings → "Offline data" → "Publishers" shows the same code. If it does not, stop and find out why.
   - Do not take the code from "Downloads": that can be another key.
   - If the link has `+`, `/` or `=` in the key (or `%2B`, `%2F`, `%3D`), write `-` for `+` and `_` for `/`, and leave out `=`.
3. In `ja/warnings/index.html`, copy the first block from the `WARNINGS` comment to below the comment. Put the newest warning first. Fill in every word in CAPITALS and delete the `no-warnings` paragraph below the comment. Do the same in `warnings/index.html`.
   - Copy the publisher's title as the app shows it, not from the link.
   - In every field, write `&`, `<` and `>` as `&amp;`, `&lt;` and `&gt;`.
   - Dates are in Japan time (JST).
   - No personal data, and no link to the publisher or its QR code.
   - If the publisher has more than one key, list each code and full key.
4. Change the "last updated" date on both pages.
5. Look at both pages, open a pull request and have it reviewed. The site shows the warning a few minutes after the merge: check it there, in both languages.

If a publisher in a warning replaces its key, add the new code and full key to the warning. Keep the old ones: phones that have not learned of the change still show the old code.

**Withdraw a warning** (it was wrong, or the problem is solved)

1. Write in the GitHub issue why the warning is withdrawn, and close the issue.
2. On both pages, replace the block with the second block from the comment, so that people who saw the warning learn that it no longer applies. There is no fixed time for how long it stays: the maintainer decides.
3. If no current warning is left, put the `no-warnings` paragraph back, above the withdrawn ones. It is in the comment too.
4. Continue with steps 4 and 5 above.
