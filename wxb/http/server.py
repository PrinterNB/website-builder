"""The request handler and routing. Same endpoints as the pre-split builder.py:

  GET  /                       ui/index.html from disk (placeholder if missing)
  GET  /ui/<any file>          resolved under ui/ by http.static (no-cache)
  GET  /api/project            project.json bytes
  POST /api/project            full model JSON -> validated + atomic save
  GET  /preview/<key>.html     rendered page (CSP sandbox header); ?base=export
                               switches to the EXPORT base for byte-diffing;
                               /preview/index.html aliases the "home" page
  GET  /preview/style.css      generated theme CSS, byte-identical to export
  GET  /preview/assets/<name>  asset bytes ONLY if name is in model["assets"]
  POST /api/upload?name=fn     raw bytes body (no multipart); regex+ext+size+magic;
                               &kind=thumb links it as its base asset's thumbnail
  DELETE /api/assets/<name>    remove one asset (file + model entry)
  POST /api/assets/prune       delete files under site/assets not in model.assets
  POST /api/export             render all pages, write style.css, copy used assets
  GET  /api/export/zip         same rendered set as a zip (stdlib zipfile)
  GET  /export-view            minimal HTML page linking every export/ file
  GET  /export/<relpath>       serves exactly one file from export/
  GET  /api/bundle             the whole site as a .wxb zip (attachment)
  POST /api/bundle?mode=       raw .wxb body -> validated, checksummed, atomic
       replace|merge           swap-in (replace) or asset-append (merge)
  POST /api/bundle/info        parse a .wxb manifest WITHOUT importing it
"""

import json
import socketserver
import urllib.parse
from http.server import BaseHTTPRequestHandler

from .. import collections, const, migrate, paths, projects as projects_mod
from .. import security, store, text, upload
from ..assets import library as assets
from ..export import do_export, make_zip
from ..export import bundle as bundle_mod
from ..registry import validate
from ..registry.schema import schema_json
from ..render.blocks import render_node
from ..render.ctx import RenderCtx
from ..render.css import gen_css
from ..render.page import render_page, render_main_payload
from . import static


class BodyTooLarge(Exception):
    """Content-Length exceeded MAX_BODY -- rejected before buffering."""


# Ceiling for ANY request body: the largest legitimate one is a .wxb bundle
# (MAX_BUNDLE). Per-route caps stay smaller; this just bounds the buffer.
MAX_BODY = bundle_mod.MAX_BUNDLE + 1024 * 1024

# The preview iframe sandbox. allow-same-origin is deliberately NOT granted
# (Phase 2 hardening): custom_html scripts cannot reach the editor API from
# inside the frame. The editor iframe attribute in ui/index.html must match --
# the effective sandbox is the intersection of both.
PREVIEW_SANDBOX = "sandbox allow-forms allow-popups allow-scripts allow-modals"

PLACEHOLDER_UI = ("<!doctype html><meta charset=\"utf-8\"><title>Editor UI</title>"
                  "<p>editor UI loading — see ui/ (index.html and its js/ styles/ go here)</p>")


def _threading_http_class():
    import http.server  # module import: name may or may not exist in 3.9
    cls = getattr(http.server, "ThreadingHTTPServer", None)
    if cls is None:  # Python 3.9 fallback: same recipe as 3.11+'s stdlib class
        cls = type("ThreadingHTTPServer", (socketserver.ThreadingMixIn, http.server.HTTPServer),
                   {"daemon_threads": True})
    return cls


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return  # quiet request log; keep stderr clean for test runs

    def _send(self, code, ctype, body, extra_headers=None):
        if not isinstance(body, bytes):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _read_body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            n = 0
        if n <= 0:
            return b""
        # Plan 9.5: reject on Content-Length BEFORE buffering. The per-route
        # caps (MAX_UPLOAD / MAX_BUNDLE) used to fire only after the whole
        # body sat in memory. This is the ceiling any route can accept; the
        # smaller per-route checks still run after parse.
        if n > MAX_BODY:
            raise BodyTooLarge(n)
        return self.rfile.read(n)

    def _json(self, obj, code=200):
        self._send(code, "application/json", json.dumps(obj))

    def _not_found(self, what):
        body = ("<!doctype html><meta charset=\"utf-8\"><title>404</title>"
                "<p>404 — no route for %s</p>" % text.esc(what))
        self._send(404, "text/html; charset=utf-8", body)

    def _guess_type(self, name):
        return static.guess_type(name)

    def do_GET(self):
        try:
            self.route_get()
        except Exception as e:
            self._send(500, "text/plain; charset=utf-8", "handler failed: %r" % e)

    def do_POST(self):
        try:
            self.route_post()
        except BodyTooLarge:
            self._send(413, "text/plain; charset=utf-8", "request body too large")
        except Exception as e:
            self._send(500, "text/plain; charset=utf-8", "handler failed: %r" % e)

    def do_DELETE(self):
        try:
            self.route_delete()
        except Exception as e:
            self._send(500, "text/plain; charset=utf-8", "handler failed: %r" % e)

    # -- routes ------------------------------------------------------------
    def route_get(self):
        parsed = urllib.parse.urlparse(self.path)
        p, q = parsed.path, urllib.parse.parse_qs(parsed.query)

        if p == "/":
            page = paths.UI_DIR / "index.html"
            if page.is_file():
                self._send(200, "text/html; charset=utf-8",
                           security.inject_csrf_meta(page.read_bytes()))
            else:
                self._send(200, "text/html; charset=utf-8", PLACEHOLDER_UI)
            return
        if p.startswith("/ui/"):
            # any real file under ui/ (js/, styles/, ...), never anything else
            f = static.resolve_ui_path(p[len("/ui/"):])
            if f is not None:
                self._send(200, static.guess_type(f.name), f.read_bytes(),
                           {"Cache-Control": "no-cache"})
            else:
                self._not_found(p)
            return
        if p == "/api/project":
            model = store.load_model()
            if isinstance(model, dict):
                # the migrated, default-filled model: the client never migrates
                self._send(200, "application/json",
                           json.dumps(model, ensure_ascii=False).encode("utf-8"))
            else:
                self._json({"ok": False, "error": "no project"})
            return
        if p == "/api/projects":
            self._json({"ok": True, "current": str(paths.SITE),
                        "recent": projects_mod.recent()})
            return
        if p == "/api/schema":
            self._send(200, "application/json", schema_json().encode("utf-8"))
            return
        if p == "/api/history":
            self._json({"ok": True, "rev": store.read_rev(), "entries": store.history()})
            return
        if p.startswith("/api/history/"):
            tail = p[len("/api/history/"):]
            model = store.history_model(tail)
            if model is None:
                self._not_found(p)
                return
            self._json({"ok": True, "rev": tail, "model": model})
            return
        if p.startswith("/preview/"):
            self.route_preview(p[len("/preview/"):], q)
            return
        if p == "/api/export/zip":
            model = store.load_model()
            if not isinstance(model, dict):
                self._not_found(p)
                return
            self._send(200, "application/zip", make_zip(model),
                       {"Content-Disposition": 'attachment; filename="site.zip"'})
            return
        if p == "/api/bundle":
            model = store.load_model()
            if not isinstance(model, dict):
                self._not_found(p)
                return
            meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
            name = bundle_mod.slug_for(meta.get("name")) + ".wxb"
            self._send(200, "application/zip", bundle_mod.build_bundle(model),
                       {"Content-Disposition": 'attachment; filename="%s"' % name})
            return
        if p == "/export-view":
            self._send(200, "text/html; charset=utf-8", self.export_view_page())
            return
        if p.startswith("/export/"):
            self.route_export_file(p[len("/export/"):])
            return
        self._not_found(p)

    def _drain_body(self):
        """Discard the request body before answering a rejected POST. Without
        this the client is still writing when we close, and a large body (a
        .wxb upload) turns a clean 403 into a broken pipe on their side."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            return
        while n > 0:
            chunk = self.rfile.read(min(n, 65536))
            if not chunk:
                return
            n -= len(chunk)

    def _request_allowed(self):
        """Origin gate + CSRF gate for every mutating request."""
        if not security.origin_ok(self.headers.get("Origin")):
            self._drain_body()
            self._send(403, "text/plain; charset=utf-8", "forbidden Origin")
            return False
        if not security.csrf_ok(self.headers):
            self._drain_body()
            self._send(403, "text/plain; charset=utf-8", "missing or bad X-WXB-Token")
            return False
        return True

    def route_post(self):
        if not self._request_allowed():
            return
        p = urllib.parse.urlparse(self.path).path
        if p == "/api/project":
            body = self._read_body()
            try:
                model = json.loads(body.decode("utf-8"))
            except (UnicodeError, ValueError) as e:
                self._json({"ok": False, "errors": ["invalid JSON: %s" % e]}, 400)
                return
            expect_rev = None
            if isinstance(model, dict) and "__rev" in model:
                expect_rev = model.pop("__rev")  # CAS token; absent = force save
            model = migrate.migrate_model(model)
            errors = validate.validate_model(model)
            if errors:
                self._json({"ok": False, "errors": errors}, 400)
                return
            try:
                rev = store.save_model(model, expect_rev=expect_rev)
            except store.Conflict as c:
                self._json({"ok": False, "conflict": True, "rev": c.current,
                            "model": c.model}, 409)
                return
            self._json({"ok": True, "rev": rev})
            return
        if p == "/api/projects/pick":
            # blocks this thread until the Finder dialog closes -- fine on a
            # ThreadingHTTPServer, and the user is the one holding the dialog
            path, err = projects_mod.pick_folder()
            if path:
                self._json({"ok": True, "path": path})
            elif err:
                self._json({"ok": False, "error": err})
            else:
                self._json({"ok": False, "cancelled": True})
            return
        if p == "/api/projects/open":
            body = self._read_body()
            try:
                req = json.loads(body.decode("utf-8"))
            except (UnicodeError, ValueError):
                req = {}
            raw = req.get("path") if isinstance(req, dict) else None
            ok, detail = projects_mod.open_project(raw)
            if ok:
                self._json({"ok": True, "path": detail})
            else:
                self._json({"ok": False, "error": detail}, 400)
            return
        if p == "/api/render-blocks":
            body = self._read_body()
            try:
                req = json.loads(body.decode("utf-8"))
            except (UnicodeError, ValueError) as e:
                self._json({"ok": False, "error": "invalid JSON: %s" % e}, 400)
                return
            blocks = req.get("blocks") if isinstance(req, dict) else None
            if not isinstance(blocks, list):
                self._json({"ok": False, "error": "blocks must be a list"}, 400)
                return
            if len(blocks) > 500:
                self._json({"ok": False, "error": "too many blocks (max 500)"}, 400)
                return
            model = store.load_model()
            # edit=True: patch-block replaces [data-wb] outerHTML wholesale, so
            # the response must carry the same wrappers the live page has
            ctx = RenderCtx(model if isinstance(model, dict) else {}, "/preview/", True)
            try:
                html = [render_node(b, ctx) for b in blocks]
            except Exception as e:
                self._json({"ok": False, "error": "render failed: %r" % e}, 500)
                return
            self._json({"ok": True, "html": html})
            return
        if p == "/api/upload":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            name = (q.get("name") or [None])[0]
            kind = (q.get("kind") or [None])[0]
            data = self._read_body()
            result = upload.handle_upload(name, data, kind=kind)
            self._json(result, 200 if result.get("ok") else 400)
            return
        if p == "/api/assets/prune":
            removed = assets.sweep_orphans()
            self._json({"ok": True, "removed": removed})
            return
        if p == "/api/render-page":
            body = self._read_body()
            try:
                req = json.loads(body.decode("utf-8"))
            except (UnicodeError, ValueError) as e:
                self._json({"ok": False, "error": "invalid JSON: %s" % e}, 400)
                return
            key = req.get("key") if isinstance(req, dict) else None
            model = store.load_model()
            if not isinstance(model, dict) or not isinstance(key, str) or key not in text.page_keys(model):
                self._json({"ok": False, "error": "unknown page"}, 404)
                return
            payload = render_main_payload(model, key)
            # "key" lets the client drop a stale patch that lands after the
            # user switched pages (runMainPatch's staleness guard)
            self._json({"ok": True, "key": key, "html": payload["html"], "css": payload["css"],
                        "header": payload["header"], "footer": payload["footer"]})
            return
        if p == "/api/restore":
            body = self._read_body()
            try:
                req = json.loads(body.decode("utf-8"))
            except (UnicodeError, ValueError):
                req = {}
            rev = req.get("rev") if isinstance(req, dict) else None
            model = store.history_model(rev)
            if not isinstance(model, dict):
                self._json({"ok": False, "error": "no such revision"}, 404)
                return
            errors = validate.validate_model(model)
            if errors:
                self._json({"ok": False, "errors": errors}, 400)
                return
            new_rev = store.save_model(model)
            self._json({"ok": True, "rev": new_rev})
            return
        if p == "/api/bundle" or p == "/api/bundle/info":
            self.route_bundle(p)
            return
        if p == "/api/export":
            model = store.load_model()
            if not isinstance(model, dict):
                self._json({"ok": False, "errors": ["no project"]}, 400)
                return
            self._json(do_export(model))
            return
        self._not_found(p)

    def route_bundle(self, p):
        """POST /api/bundle[?mode=replace|merge] and POST /api/bundle/info.
        Raw zip body, the same no-multipart pattern as /api/upload. /info parses
        the manifest and answers WITHOUT importing -- it powers the
        "are you sure?" dialog, so it must never touch site/."""
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        mode = (q.get("mode") or ["replace"])[0]
        data = self._read_body()
        if len(data) > bundle_mod.MAX_BUNDLE:
            self._json({"ok": False,
                        "error": "bundle is too large (max %d MB)"
                                 % (bundle_mod.MAX_BUNDLE // (1024 * 1024))}, 400)
            return
        try:
            if p == "/api/bundle/info":
                self._json(bundle_mod.bundle_info(data))
                return
            self._json(bundle_mod.import_bundle(data, mode=mode))
        except bundle_mod.BundleError as e:
            self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:  # a failed import must never leave a 500 behind
            self._json({"ok": False, "error": "import failed: %r" % e}, 400)

    def route_preview(self, tail, q):
        if tail in ("editor.css", "editor-runtime.js"):
            # map onto ui/runtime/ -- files that run INSIDE the user's page
            name = "runtime.css" if tail == "editor.css" else "runtime.js"
            f = paths.UI_DIR / "runtime" / name
            if f.is_file():
                self._send(200, static.guess_type(name), f.read_bytes(),
                           {"Cache-Control": "no-cache"})
            else:
                self._not_found(tail)
            return
        if tail == "style.css":
            model = store.load_model()
            if not isinstance(model, dict):
                self._not_found(tail)
                return
            self._send(200, "text/css; charset=utf-8", gen_css(model))
            return
        if tail.startswith("assets/"):
            # dict-membership in model["assets"] is the path-traversal guard
            name = tail[len("assets/"):]
            model = store.load_model()
            assets = (model or {}).get("assets") if isinstance(model, dict) else None
            if isinstance(assets, dict) and name in assets and text.asset_on_disk(name):
                self._send(200, self._guess_type(name), (paths.ASSETS_DIR / name).read_bytes())
            else:
                self._not_found(tail)
            return
        if tail.endswith(".html"):
            key = tail[:-5]
            model = store.load_model()
            if not isinstance(model, dict):
                self._not_found(tail)
                return
            if key not in text.page_keys(model) and key == "index":
                key = "home"  # preview alias: the export calls the home page index.html
            if key not in text.page_keys(model):
                self._not_found(tail)
                return
            base = "" if (q.get("base") or [""])[0] == "export" else "/preview/"
            # base=export FORCES edit off even if ?edit is present: that is what
            # makes preview/export parity structurally guaranteed, not hopeful
            edit = ("edit" in q) and base != ""
            # ?item=<id> renders an item-template page against ONE collection
            # item: /preview/blog-post.html?item=i_1&edit=1
            page = next((p for p in model.get("pages", [])
                         if isinstance(p, dict) and p.get("key") == key), None)
            item, coll = None, None
            item_id = (q.get("item") or [None])[0]
            if item_id and isinstance(page, dict) and page.get("collection"):
                coll = collections.get_collection(model, page["collection"])
                item = next((it for it in collections.items_of(model, page["collection"])
                             if it.get("id") == item_id), None)
                if item is None:
                    self._not_found(tail)
                    return
            doc = render_page(model, key, base, edit, item=item, collection=coll)
            self._send(200, "text/html; charset=utf-8", doc,
                       {"Content-Security-Policy": PREVIEW_SANDBOX})
            return
        self._not_found(tail)

    def route_delete(self):
        """DELETE /api/assets/<name> -- same Origin+CSRF gates as POST."""
        if not self._request_allowed():
            return
        p = urllib.parse.urlparse(self.path).path
        if not p.startswith("/api/assets/"):
            self._not_found(p)
            return
        name = p[len("/api/assets/"):]
        if not name or "/" in name or ".." in name or not const.ASSET_KEY_RE.match(name):
            self._json({"ok": False, "error": "invalid asset name"}, 400)
            return
        ok, error = assets.delete_asset(name)
        if not ok:
            self._json({"ok": False, "error": error}, 400)
            return
        self._json({"ok": True, "rev": store.read_rev()})

    def route_export_file(self, rel):
        if not const.export_rel_ok(rel):   # regex alone accepts ".." segments
            self._not_found("/export/" + rel)
            return
        f = paths.EXPORT_DIR / rel
        if f.is_file():
            self._send(200, self._guess_type(rel), f.read_bytes())
        else:
            self._not_found("/export/" + rel)

    def export_view_page(self):
        import os
        names = []
        if paths.EXPORT_DIR.is_dir():
            for f in paths.EXPORT_DIR.rglob("*"):
                if f.is_file():
                    names.append(str(f.relative_to(paths.EXPORT_DIR)).replace(os.sep, "/"))
        names.sort()
        # escape BOTH: a filename from disk lands in the href (quote-safe
        # esc), not just the label
        links = "".join('<a href="/export/%s">%s</a><br>' % (text.esc(n), text.esc(n))
                        for n in names)
        return ("<!doctype html><meta charset=\"utf-8\"><title>Export</title>"
                "<h2>export/ (%d files)</h2>%s" % (len(names), links))