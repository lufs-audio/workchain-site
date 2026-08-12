# Font sources

These files are the source of truth for `assets/fonts.css`. They are build inputs,
not published assets — `site.yaml` does not list `src/` under `build.publish`, and
`scripts/verify` fails if one ever turns up inside the artifact.

| File | Family | Weight | Role |
|---|---|---|---|
| `hostgrotesk-800.woff2.b64` | Host Grotesk | 800 | display — `h1`, the wordmark |
| `publicsans-var.woff2.b64` | Public Sans | 300–500 (variable) | body |
| `spacemono-400.woff2.b64` | Space Mono | 400 | **load-bearing** — the hero canvas draws in this |
| `spacemono-700.woff2.b64` | Space Mono | 700 | mono at 700 — buttons |

## Why `.b64`

They are committed base64-encoded, one line per file, because the agent tooling
that maintains this repo can only commit UTF-8 text. The extension is honest about
it on purpose: this repo previously shipped a `logo-outline-mask.png` that was
actually base64 text, served as `image/png`, and anything fetching it as an image
got garbage. A file should say what it is.

Decoded, each payload is byte-identical to the woff2 Google serves.
`scripts/gen-fonts` decodes and checks the `wOF2` signature every time it runs, and
`scripts/verify` re-checks it against what is inlined in the CSS — so a truncated or
mangled payload fails the build rather than degrading the page. When a binary commit
path exists, replace these with real `.woff2` files and update `faces.json`; nothing
else changes.

`faces.json` is the manifest: family, style, weight, unicode-range and file. It is
what `scripts/gen-fonts` reads, and what `scripts/verify` checks the inlined bytes
against.

## Where they came from

The Google Fonts `css2` API, **latin subset only** — the same bytes the page used
to fetch from `fonts.gstatic.com`, so the rendering is unchanged:

```
https://fonts.googleapis.com/css2?family=Host+Grotesk:wght@800
  &family=Public+Sans:wght@300;400&family=Space+Mono:wght@400;700&display=swap
```

Take the `/* latin */` block for each face and download its `url(...)`. Latin is
the correct subset: every glyph on the page is ASCII plus `·`, `—`, `“ ”` and `’`,
all inside the latin range. The one exception is `↗` in the footer links, which is
outside *every* Google subset for these families and already fell back to a system
glyph before this change.

To update a face: download the woff2, `base64 -w0 the-face.woff2 > the-face.woff2.b64`,
adjust `faces.json` if the range or weight axis changed, run `scripts/gen-fonts`,
and commit both the source and the regenerated CSS.

## Licences

All three families are OFL 1.1. The full licence text for each is committed here
(`OFL-hostgrotesk.txt`, `OFL-publicsans.txt`, `OFL-spacemono.txt`) — the OFL
permits web embedding, including as a `data:` URI, and requires the licence to
travel with the font.
