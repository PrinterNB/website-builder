# Website Builder

A local, Wix-style website builder that exports **self-hostable static sites**.
One Python process (stdlib only — no pip, no npm, no build step) serves an
editor UI and renders your site from a single JSON model (`site/project.json`).
Preview and export share one renderer, so what you see on the canvas is
byte-for-byte what gets written to disk. The exported folder is plain HTML +
CSS + images: it runs on any static host, or straight off your disk.

## Run it

Serve at the default address (opens a browser tab):

```bash
python3 builder.py
```

Just serve — open http://localhost:8000 yourself:

```bash
python3 builder.py --no-browser
```

Use a different port:

```bash
python3 builder.py --port 8123
```

Work on a different site folder (relocates `project.json`, assets, history
and the export; the editor UI stays with the package):

```bash
python3 builder.py --site ~/sites/mysite
```

`--site DIR` (or `WXB_SITE=DIR`) relocates everything project-shaped —
`project.json`, `assets/`, history, the export — while the editor UI stays
with the package. A site is a folder you can git-init, back up and hand around.
First run seeds a blank site — one home page plus the header and footer, nothing else.

### Switching projects from the editor

The **Projects** button (top-left) opens a dialog with your recent project
folders, **Open project…** / **New project…** (both raise the native macOS
Finder folder picker via the server — the browser can't open one itself), and
a manual absolute-path field for other operating systems. Picking a folder
repoints the running server at it (a new folder starts as one blank page, same
as `--site`) and reloads the editor onto it. Unsaved edits ask before they're
dropped. The recent list lives in `~/.wxb/recent.json` — user-level, never in
the repo.

## Tests

The full suite (~280 tests):

```bash
python3 -m tests
```

Regenerate the frozen goldens — only after an **intentional** renderer change
(the git diff is the review):

```bash
python3 -m tests --update-golden
```

`tests/golden/` freezes the exact rendered bytes of two fixture models
(`tests/fixtures/`). The keystone invariant, checked against a real running
server: `/preview/<key>.html?base=export` must equal `render_page(model, key, "")`
and the bytes `do_export` writes, for every fixture page. `?base=export` forces
edit mode OFF. So any accidental renderer drift shows up as a git diff before
you ever export a real page — regenerate goldens only when a change is
deliberate, and let the diff be the review. Client-side syntax gate:
`node --input-type=module --check < file` for every file under `ui/`.

## Layout

    builder.py       entry shim (python3 builder.py -> wxb.app.main())
    wxb/             the app, stdlib only:
      app.py           CLI (--site/--port/--no-browser) + server startup
      paths.py         filesystem layout; --site relocation lives here
      blocks/          one module per block family (text, media, layout,
                       form, collections, embed, ...) — registered into
                       wxb/registry, which describes each block's fields
      render/          the ONE renderer: page assembly, block HTML,
                       generated CSS, edit-mode overlay
      export/          the export map, SEO files, .wxb bundles, the
                       collections fan-out
      http/            the server + the ui/ static resolver
      store.py         cached model load, atomic locked save, CAS revisions
      collections.py   the collections engine (slugs, sorting, drafts)
      assets/          upload guards, header-only dimension sniffing
    ui/              the editor: index.html shell, js/ + panels/ + canvas/
                     (native ES modules, no bundler), runtime/ (the script
                     that runs INSIDE the preview iframe), styles/
    tests/           python3 -m tests; fixtures + goldens included
    site/ export/    gitignored working data (model, uploads, export)

## Editing

Open `http://localhost:8000`. The preview iframe dominates the window; an icon
rail on the left switches the side panel between six tabs.

- **On the canvas**: click a block to select it (outline + a floating toolbar
  above it), hover for outlines, and type straight into headings, paragraphs,
  quotes, strips and box titles — inline text editing, caret preserved. Drag a
  chip from the Add tab onto the canvas for an insertion line and a block that
  lands where you dropped it; drag existing blocks to reorder. Cmd/Ctrl+Z and
  Cmd/Ctrl+Shift+Z undo/redo (rapid typing coalesces into one step).
- **Top bar**: Desktop / Tablet / Phone reflow the page at 768 px / 390 px
  without touching the model; Preview toggles presentation mode (canvas
  affordances hidden); Export runs the export right from anywhere.
- **Add tab**: element chips (Text, Image, Button, photo button, Strip,
  Divider, Quote, Box, Gallery, Video, List, Anchor, Custom HTML/CSS, Social,
  Contact card, Form) plus Add-Sections presets (Welcome, About, Features,
  Pricing, Promo, Gallery, Contact). Embed Code is draggable like a chip.
- **Pages & Menu tab**: add/rename/re-key/reorder/delete pages, the site menu
  and footer links, per-page header/footer overrides.
- **Site Design tab**: accent (swatches or hex), colors, font, content width,
  theme presets. **My Designs**: save selected blocks as a named design and
  re-add them to any page later.
- **Page Structure tab**: the layers tree — the page's block tree, indented,
  containers (section/container/columns/column) recursing into children — with
  a schema-driven inspector underneath: every field the server describes for a
  block type, built from the registry, no hardcoded forms.
- **Collections & Items tab**: define collections (fields, slug/date/draft
  roles), add/edit/delete items, bind a page as the item template.
- **Export & Settings tab**: export, download the zip, reset, and the .wxb
  bundle download/import.

Paragraph text supports `**bold**`, `*italic*`, `[label](to:pagekey)` internal
and `[label](https://…)` external links. Every edit autosaves; opening the same
site in two tabs and saving both raises a conflict modal (reload theirs, or
overwrite with yours). The server keeps a restorable history in
`site/.history`.

## Features

- **Pages, menu, overrides** — multi-page sites, header/footer menus with
  per-page overrides, anchors, buttons that link to pages or URLs.
- **Design system** — accent/palette/font/width theme with presets and
  swatches; re-theming patches the preview live (a CSS swap, no reload).
- **My designs** — named, re-usable block groups stored in the model.
- **Media** — upload with header-only dimension sniffing (PNG/JPEG/GIF/WebP/
  SVG, no decoding, so `<img>` gets width/height and the export has no layout
  shift); the upload endpoint also accepts browser-generated WebP thumbnails
  (`?kind=thumb`) which link back to their base asset.
- **SEO** — set `site.url` in the model and the export grows `sitemap.xml`,
  `robots.txt`, `404.html`, per-page canonical, OG/Twitter meta and JSON-LD
  (`WebSite` site-wide, `Article` for collection items). `site.url_style:
  "dirs"` switches URLs to clean `slug/index.html` paths with per-page `slug`
  overrides. Without `site.url` nothing half-absolute is ever emitted.
- **Custom code + analytics** — `meta.custom_code.{head, body_end}` is
  injected verbatim into preview AND export (see Limits);
  `meta.custom_code.analytics_id` emits a privacy-respecting GoatCounter tag.
- **Forms** — a `form` block in three modes: `netlify` (Netlify does the
  server side), `endpoint` (Formspree, Formsubmit.co, Basin, Getform — any
  host), `mailto` (works everywhere, loses half the submitters; the fallback).
  Includes a honeypot field. See Limits: without one of those three, a static
  form cannot deliver at all.
- **Collections / blog** — define collections, write items once, and a bound
  item-template page fans out at export into `posts/<slug>/index.html` per
  item, a listing page (optionally statically paginated), one page per tag,
  an RSS `feed.xml` (needs `site.url`), `search.json`, and `search.js` — a
  ~70-line dependency-free search widget (token matching, `wxbSearch(query)`,
  auto-binds any `[data-wxb-search]` input). Drafts are filtered from every
  published output.
- **`.wxb` bundles** — download the whole site (model + assets) as a zip with
  a checksummed manifest; import verifies checksums, caps sizes before
  decompressing, validates the model, and swaps atomically keeping one
  recoverable previous generation.
- **`--site` relocation** — run several sites from one checkout, or point the
  builder at a folder that already exists: `WXB_SITE=~/sites/blog builder.py`.

## Limits — what a static target cannot do

Honest list, same as the one in the product's own help copy:

- **Form delivery needs a third party.** No server of its own means a form is
  a Netlify form, a POST to a form service, or a mailto. There is no fourth
  option on a plain static host.
- **No comments, no logins/memberships, no store/checkout** (link out to
  Stripe Payment Links or Gumroad instead), **no A/B testing, no
  personalisation, nothing real-time.**
- **No server-verified spam protection** — reCAPTCHA/hCaptcha need a server to
  verify against; the form's honeypot cuts noise but is not a security control.
- **Drafts are filtered at export, not secret.** A draft lives in
  `project.json` and in every `.wxb` bundle; it never reaches a published file.
- **Raw-injection surfaces, on purpose:** `custom_html` blocks, custom HTML/CSS
  fields, and `meta.custom_code` are injected verbatim — no escaping — and the
  preview sandbox grants scripts, so their code runs in preview AND in the
  exported files. Ordinary text everywhere else is escaped first. Use these
  deliberately; they are also why you should only export sites you built.
- **Static search is fine to ~1000 pages.** `search.js` loads the whole
  `search.json` in the browser; beyond that, use a real search service.
- **Multi-language** *can* work statically (`/fr/` trees) but is a large
  feature and is not built.

## Hosting the export

The exported folder is self-contained with relative links — any static host
works. Quick local serve of the export:

```bash
python3 -m http.server 9000 -d export
```

…or GitHub Pages / Netlify / Cloudflare Pages / drag-and-drop into any web
server. Video embeds load their iframe from YouTube/Vimeo, so they need
internet while a page is viewed; everything else (pages, styles, images) works
offline.

## Privacy

`site/` and `export/` are gitignored: your real pages and uploads stay on your
disk and are never pushed if you version-control this repo. The server binds
to 127.0.0.1 only, gates every mutating request with Origin + CSRF checks, and
talks to nothing else — no telemetry, no CDN, no fonts fetched behind your
back.