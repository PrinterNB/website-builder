# STATUS — Wix-class builder build (checkpoint)

Last updated: 2026-12-05, after Phase 2 pushed to GitHub (`382fba2`).

## How to run / verify

- `python3 builder.py` → editor at http://localhost:8000 (shim → `wxb.app.main()`).
- `python3 -m tests` → full suite (was 113 green at last commit; agents in flight may add more).
- `python3 -m tests --update-golden` regenerates `tests/golden/` — the git diff IS the review.
- Parity invariant: `/preview/<key>.html?base=export` must equal `render_page(model,key,"")`
  and `do_export` bytes. `?base=export` forces edit-mode OFF — never regenerate goldens
  without an intentional, listed reason.
- Client syntax gate: `node --input-type=module --check < file` for every `ui/js|canvas|panels` file.

## Done (committed + pushed)

- **Phase 0** `6b47f3a` — module split (`wxb/` package, `ui/js` ES modules, `ui/styles`), test
  harness, static resolver, store cache+lock. Export byte-identical to pre-split baseline.
- **Phase 1** `c23af67` — block registry (BlockSpec/FieldSpec, lazy self-loading), node ids +
  props namespacing, v1→v2 migration (idempotent, render-stable vs goldens), `GET /api/schema`,
  `POST /api/render-blocks`.
- **Phase 2 server + Phase 3 server** `e229900` — sandbox drops `allow-same-origin`; Origin+CSRF
  gates (`wxb/security.py`); edit-mode overlay (`render/overlay.py`, `ctx.edit`); in-frame
  runtime (`ui/runtime/runtime.js|css` served at `/preview/editor.css|editor-runtime.js`);
  `POST /api/render-page`; CAS `__rev`→409; server history (`site/.history`, `/api/history`,
  `/api/restore`); atomic locked `do_export`; Wix shell markup + `chrome.css`; FieldSpecs for
  all 16 types; containers (section/container/columns/column) with recursive rendering,
  MAX_DEPTH=12, placement rules; responsive style overrides (generated whitelisted classes);
  presets/theme-presets/swatches in schema (`wxb/templates/library.py`).
- **Phase 2 client** `382fba2` — `ui/canvas/{bridge,controller,toolbar}.js` (sid handshake,
  commit()-with-undo funnel, 120ms block patches, patch-main, patch-theme), `ui/js/{api,chrome}.js`
  (CSRF transport, topbar/rail/panel host, conflict modal), panels rewired (cards/add/design/
  menus/pages/upload/export route through controller; chips+presets draggable). CSRF token added
  to upload/export fetches post-review.

## Done since the checkpoint

- **Phase 4 server** committed `b04e9ab` (media/SEO/custom-code/templates; 157 tests).
- **Phase 3 client** committed `5ff9355` (schema-driven inspector + controls covering all 18
  kinds, layers tree, buildCard/fields.js/upload.js deleted, schema.js accessors, controller
  addChild/moveChild/removeProp/updateStyleMobile + recursive findBlock).

- **Phase 5 server** committed `412259b`: .wxb bundles + safe import, --site/--port/WXB_SITE
  (paths.configure), form block (netlify/endpoint/mailto + honeypot), collections/blog engine
  (refs, collection_list/item, export fan-out incl. RSS + search.json + static pagination,
  draft filtering). 277 tests green. Also fixed a .gitignore bug that had silently dropped
  wxb/export/seo.py from the Phase 4 commit. Deferred: vanilla search.js for the exported
  site, tag-page pagination, rich_text block.

## In flight (uncommitted, do not disturb)

- **Phase 5 client agent** — owns `ui/`: bundle download/import UI (confirm modal via
  /api/bundle/info), new "Data" rail tab (collections manager, item editor, page binding),
  all mutations through controller.commit.

## Remaining (NOT started — do not begin without explicit go-ahead)

1. **Verify + commit the Phase 5 server agent** (run `python3 -m tests`, commit wxb/+tests/+
   builder.py selectively — ui/ belongs to nobody right now; push with noreply identity).
2. **Phase 5 client UI** (bundles import/export buttons, collections/items editor, search
   widget) — launch once the Phase 5 server agent reports, so the client builds against the
   FINAL route/response shapes.
3. **Phase 4 client UI** — media picker panel (grid + upload w/ browser-side thumbs via
   canvas.toBlob webp → `POST /api/upload?name=x.640.webp&kind=thumb`), SEO/site-settings
   panel (site.url, url_style, per-page slug/seo), custom-code editor (danger-badged, third
   raw-injection surface), template gallery applying `templates` from schema.
3. **Phase 5** — (a) collections/blog: `collections[]`+`items{}` model, item-template pages
   (`page.template`), `ref`-bound blocks, `collection_list`/`collection_item` blocks, export
   fan-out (`posts/<slug>/index.html` + listing + tags + `feed.xml` via xml.etree +
   `search.json` + ~40-line vanilla search.js), draft filtering; (b) form builder: `form`
   block, modes netlify/endpoint/mailto, limits copy in UI; (c) `.wxb` bundles: zip +
   manifest.json (sha256s, model_version guard), safe import (no extractall, size/count caps,
   incoming dir + atomic swap, keep one .prev gen), `GET/POST /api/bundle`,
   `POST /api/bundle/info`; (d) `--site <dir>` / `WXB_SITE` via a SiteLayout in `wxb/paths.py`
   (modules already read `paths.X` at call time — mostly mechanical).
4. **Final pass** — full e2e per plan §15, README rewrite (structure/tests/limits), delete
   dead code (`ui/js/sidebar.js` old-shell refs; `fields.js` if the Phase 3 agent didn't),
   version-history panel UI if room.

## Known quirks / decisions

- `moveBlockTo(id, index)` uses FINAL-position semantics (documented in controller.js).
- Editor commits use `PrinterNB@users.noreply.github.com` (GitHub blocks the iCloud email).
- Client-side fallbacks (KNOWN_TYPES/TYPE_LABELS/PRESETS constants) intentionally remain for
  schema-less boot; schema wins when loaded.
- `ui/js/sidebar.js` still references dead shell ids (#sidebar/#collapse-btn/#device-read) —
  harmless no-ops, cleanup listed in Remaining.
- Git history: Phase 0–2 commits were rewritten (commit-tree) to fix author email; trees and
  messages unchanged.