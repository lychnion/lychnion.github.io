# lychnion-site

Temporary landing page for Lychnion (リクニオン), in English (`index.html`, the default) and Japanese (`ja/`).
Plain static files, no build step. Served by GitHub Pages at https://lychnion.com (custom domain set by the `CNAME` file).

- `assets/style.css`: shared styles, light and dark mode follow the system setting.
- `assets/og-ja.png`, `assets/og-en.png`: share images, made from `tools/og.html` with `tools/render-og.sh`.
- Local preview: `python3 -m http.server 8765`

## Warnings about publishers

`ja/warnings/` and `warnings/` list public warnings about harmful publishers. When to warn, and what to check first: [abuse-response.md](https://github.com/lychnion/lychnion/blob/main/docs/abuse-response.md). A wrong accusation does harm too.

**Add a warning**

1. Open the public GitHub issue in `lychnion/lychnion` first. The warning links to it.
2. In `ja/warnings/index.html`, copy the block from the `WARNINGS` comment to below the comment. Put the newest warning first. Fill in every word in CAPITALS and delete the `no-warnings` paragraph. Do the same in `warnings/index.html`.
   - The key code is the first 8 characters of the full key. The app shows only this code. If the publisher has more than one key, list each code and key.
   - Dates are in Japan time (JST).
   - No personal data, and no link to the publisher or its QR code.
   - The publisher chose its own title. Write `&`, `<` and `>` in it as `&amp;`, `&lt;` and `&gt;`.
3. Change the "last updated" date on both pages.
4. Look at both pages, open a pull request and have it reviewed. The site shows the warning a few minutes after the merge: check it there, in both languages.

**Withdraw a warning** (it was wrong, or the problem is solved)

1. Write in the GitHub issue why the warning is withdrawn, and close the issue.
2. On both pages, delete the block. In its place, write one paragraph with the publisher name, the key code, the date, the reason and the link to the issue, so that people who saw the warning learn that it no longer applies.
3. If no warning is left, put the `no-warnings` paragraph back, from the git history. Change the "last updated" date, then continue as in step 4 above.
