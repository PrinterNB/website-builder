# Website Builder

A local, stdlib-only website builder. A small Python server (entry shim
`builder.py`, app in the `wxb/` package) serves an editor UI and renders the
site from a single JSON model (`site/project.json`). Preview and export share
one renderer, so what you see is byte-for-byte what gets written.

## Run it

    python3 builder.py              # opens http://localhost:8000 in your browser
    python3 builder.py --no-browser # just serve; open localhost:8000 yourself

First run seeds a two-page demo project. Everything (model, uploads, export)
lives in folders next to `builder.py`.

## Tests

    python3 -m tests                   # full suite (parity, render, export, HTTP, store)
    python3 -m tests --update-golden   # regenerate tests/golden after an intentional
                                       # renderer change; the git diff IS the review

The keystone test asserts the preview/export byte-parity invariant against a
real running server: `/preview/<key>.html?base=export` must equal
`render_page(model, key, "")` and the file `do_export` writes, for every
fixture page. `tests/golden/` freezes the exact rendered bytes of two fixture
models (`tests/fixtures/`) so any accidental renderer drift shows as a diff.

## Layout

    builder.py       entry shim (python3 builder.py -> wxb.app.main())
    wxb/             the app: paths, const, text safety, render/ (blocks, page,
                     generated CSS), store (cached load + atomic save), validate,
                     upload, seed, export, http/ (server + ui/ static resolver)
    ui/              editor chrome: index.html shell, js/ (native ES modules,
                     no build step), styles/ (plain CSS files)
    tests/           python3 -m tests; fixtures + goldens included
    site/ export/    gitignored working data (model, uploads, exported site)

## Editing

Open `http://localhost:8000`. The collapsible sidebar works in Wix order:

- **Add Elements** chips: Text (heading, paragraph), Image, Button (incl. photo
  buttons), Strip (full-bleed band), Decorative (divider, quote, box), Gallery,
  Video (YouTube/Vimeo embed or link card), List (bullets/numbered), Anchor
  (in-page jump target, buttons can carry `anchor`), Embed Code (raw HTML/CSS),
  Social, Contact card.
- **Add Sections** presets: Welcome, About Me, Features, Pricing, Promo strip,
  Photo gallery, Contact — each inserts a ready-made block group.
- **Pages & Menu**: add/rename/re-key/reorder/delete pages, site menu + footer
  links, per-page header/footer overrides.
- **Site Design**: accent (swatches or hex), page/text colors, font, content
  width. **My Designs**: save any blocks as a named design in `model.designs`
  and re-add them to any page later.
- **Page Structure** cards (edit in place, reorder by drag, duplicate, delete)
  and **Export & Reset**.
- The preview iframe dominates the window; Desktop / Tablet / Phone buttons
  reflow the page at 768 px / 390 px without touching the model.

Paragraph text supports `**bold**`, `*italic*`, `[label](to:pagekey)` internal
and `[label](https://…)` external links. Changes autosave to `POST /api/project`.

## Export

Hit **Export site** (`POST /api/export`): writes `export/` — one HTML per page +
`style.css` + only the referenced assets (gallery assets included). Also
downloadable as a zip (`/api/export/zip`) and listable at `/export-view`.

## Hosting the export

The exported folder is self-contained with relative links — any static host works:

    python3 -m http.server 9000 -d export   # quick local serve

or GitHub Pages / Netlify / Cloudflare Pages / drag-and-drop into any web server.
Video embeds load their iframe from YouTube/Vimeo, so they need internet while
you view a page; everything else (pages, styles, images) works offline.

Out of scope, unlike Wix: its CMS apps — Blog, Store, Bookings, Events,
Restaurants, Community — need a dynamic service; this static-file builder only
renders pages and copies assets. External services are reached via buttons and
video embeds.

## Privacy

`site/` and `export/` are gitignored: your real pages and uploads stay on your
disk and are never pushed if you version-control this repo. Delete the seed demo
with "Reset to blank project" in the editor.

## Warning: custom HTML is raw

`custom_html` blocks are injected verbatim (no escaping) and the preview sandbox
grants scripts, so their `<script>` tags run **both** in the live preview and in
the exported files. Ordinary text everywhere else is escaped first. Use it
deliberately.
