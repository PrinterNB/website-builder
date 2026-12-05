# STATUS — Wix-class builder build (checkpoint)

Last updated: 2026-12-05 — ALL PHASES COMPLETE, final audit done, hardening batch committed.

## How to run / verify

- `python3 builder.py` → editor at http://localhost:8000 (shim → `wxb.app.main()`).
- `python3 -m tests` → full suite (was 113 green at last commit; agents in flight may add more).
- `python3 -m tests --update-golden` regenerates `tests/golden/` — the git diff IS the review.
- Parity invariant: `/preview/<key>.html?base=export` must equal `render_page(model,key,"")`
  and `do_export` bytes. `?base=export` forces edit-mode OFF — never regenerate goldens
  without an intentional, listed reason.
- Client syntax gate: `node --input-type=module --check < file` for every `ui/js|canvas|panels` file.

## Done (committed + pushed)

- **Phase 0** — module split (`wxb/` package, `ui/js` ES modules, `ui/styles`), test harness,
  static resolver, store cache+lock. Export byte-identical to the pre-split baseline.
- **Phase 1** — block registry (BlockSpec/FieldSpec, lazy self-loading), node ids + props
  namespacing, v1→v2 migration (idempotent, render-stable vs goldens), `/api/schema`,
  `/api/render-blocks`.
- **Phase 2** — sandbox without `allow-same-origin`; Origin+CSRF gates (`wxb/security.py`);
  edit-mode overlay; in-frame runtime (`ui/runtime/`); `/api/render-page`; CAS `__rev`→409;
  server history + `/api/restore`; atomic locked export; Wix shell + chrome.css.
- **Phase 3** — schema-driven inspector covering all 18 field kinds, layers tree.
- **Phase 4** — media (dimension sniffing, thumbs), SEO (site.url, dirs slugs, sitemap/robots/
  404/canonical/JSON-LD), custom code, templates library.
- **Phase 5** — .wxb bundles + safe import, `--site/--port/WXB_SITE`, form block, collections/
  blog engine (fan-out, RSS, search.json + search.js, static pagination, draft filtering),
  Data rail tab + bundle UI.
- **Final pass** `4b784fe` — README rewrite, dead-code sweep, search.js emission.
- **Audit hardening** (this commit) — after a full read-only audit vs the plan:
  - `referenced_assets` recurses into container children (nested images were dropped
    from exports; `f61a642` fixed props, this fixed depth).
  - `do_export` builds into `export.tmp.<pid>/` then swaps (plan §8.3) — no more
    half-written trees or rmtree-then-write races.
  - `page.slug` validated (`const.SLUG_RE`, same rule as the client) — slug lands in
    export relpaths; traversal-shaped slugs are now rejected at validation.
  - `_unique_slugs` collision suffix goes through `slugify` (raw item ids could carry
    `../` into export paths).
  - `EXPORT_REL_RE` allows arbitrary depth (collection paths 404'd in `/export`) and
    `const.export_rel_ok` rejects `..`/`.` segments (raw `..` passed the old charset).
  - `/export-view` escapes the href, not just the label.
  - bridge.js postMessage guard now REQUIRES the sid after handshake (sid-less
    `wb:*` from a custom_html script used to mutate the model).
  - controller.js `updateProp`/`removeProp`/`updateStyleMobile` push onto the undo
    stack (inspector + inline edits were not undoable); `runBlockPatch` finds nested
    blocks via recursive `findBlock` (container-child edits never patched the canvas).
  - 409 no longer advances `S.rev` — autosave keeps conflicting until the modal is
    resolved; "Overwrite with mine" is now an explicit force save (no `__rev`).
  - `/api/render-page` echoes `key` (client staleness guard was dead code).
  - `_read_body` rejects oversized Content-Length before buffering (plan §9.5, 413).
  - bundle manifest/project reads go through `_read_bounded` (decompression cap).
  - CSRF token compared with `hmac.compare_digest`.
  - sitemap skips item-template pages; canonical derives from `ctx.doc_path` (generated
    listing pages no longer advertise `/_list_...` URLs).
  - 285 tests green, goldens byte-identical.

## Known plan gaps (deliberately not built — report to user)

1. **Design system (§10.3)** — no `design.{fonts,palette,spacing,radius,text_styles}`
   model section, no `--sp-*`/`--radius-*`/`--font-*` CSS vars, no web-font path.
   Themes/presets/swatches cover most of the user-visible need.
2. **Nav builder (§10.5)** — no `model.nav`, no dropdown/sticky menus; header buttons
   are a flat list.
3. **Media library grid picker** — uploads exist with thumbs, but picking is a
   `<datalist>`, not a visual grid; no browser-side `toBlob` thumb generation.
4. **Template gallery client** — full-page templates ship in the schema; no gallery UI
   applies them yet.
5. **`builder.py --check` (§15.2)** — validate-only CLI flag not implemented.
6. **"Limits" section in the Export panel (§10.9)** — limits live in the README instead.
7. Older deferrals: rich_text block, tag-page pagination, drag-into-container,
   date-kind control, version-history panel UI.

## Known quirks / decisions

- `moveBlockTo(id, index)` uses FINAL-position semantics (documented in controller.js).
- Editor commits use `PrinterNB@users.noreply.github.com` (GitHub blocks the iCloud email).
- Client-side fallbacks (KNOWN_TYPES/TYPE_LABELS/PRESETS) intentionally remain for
  schema-less boot; schema wins when loaded.
- Never regenerate `tests/golden/` without an intentional, listed reason.
- Commit trailer: `Co-Authored-By: Qwen4:35B (512K context) <noreply@anthropic.com>`,
  message must end with exactly ONE newline after it (GitHub badge requirement).
