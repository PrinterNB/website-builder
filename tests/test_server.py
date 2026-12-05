"""HTTP layer behaviour against a real server: API, upload guards, preview
asset guard, export routes. (Origin/CSRF/CAS hardening lands in Phase 2 and
gets its own tests there.)"""

import json

from tests import support


class ProjectApiTests(support.ServerCase):

    def test_get_project_returns_migrated_model(self):
        self.install("demo.json")
        status, body = self.get("/api/project")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), support.fixture_model("demo.json"))

    def test_post_valid_model_round_trips(self):
        self.install("demo.json")
        model = support.fixture_model("demo.json")
        status, body = self.post("/api/project",
                                 body=json.dumps(model).encode("utf-8"),
                                 headers={"content-type": "application/json"})
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertIn("rev", j)
        self.assertEqual(support.load_model(), model)

    def test_post_invalid_json_is_400(self):
        self.install("demo.json")
        status, body = self.post("/api/project", body=b"{not json")
        self.assertEqual(status, 400)
        self.assertFalse(json.loads(body)["ok"])

    def test_post_invalid_model_is_400_with_errors(self):
        self.install("demo.json")
        status, body = self.post("/api/project",
                                 body=json.dumps({"pages": []}).encode("utf-8"))
        self.assertEqual(status, 400)
        j = json.loads(body)
        self.assertFalse(j["ok"])
        self.assertTrue(j["errors"])

    def test_unknown_routes_404(self):
        self.install("demo.json")
        self.assertEqual(self.get("/nope")[0], 404)
        self.assertEqual(self.post("/nope")[0], 404)


class UploadTests(support.ServerCase):

    PNG = (support.FIXTURES_DIR / "assets" / "kitchen.png").read_bytes()

    def test_valid_upload(self):
        self.install("demo.json")
        status, body = self.post("/api/upload?name=up-test.png", body=self.PNG)
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertEqual(j["asset"], "up-test.png")
        self.assertIn("up-test.png", support.load_model()["assets"])
        self.assertTrue((support.paths_mod.ASSETS_DIR / "up-test.png").is_file())

    def test_bad_magic_is_400(self):
        self.install("demo.json")
        status, _ = self.post("/api/upload?name=bad.png", body=b"not an image")
        self.assertEqual(status, 400)

    def test_bad_extension_is_400(self):
        self.install("demo.json")
        status, _ = self.post("/api/upload?name=evil.txt", body=self.PNG)
        self.assertEqual(status, 400)

    def test_bad_name_is_400(self):
        self.install("demo.json")
        for name in ("../escape.png", "a%20b.png", ""):
            status, _ = self.post("/api/upload?name=%s" % name, body=self.PNG)
            self.assertEqual(status, 400, msg="name %r was accepted" % name)

    def test_oversized_upload_is_400(self):
        self.install("demo.json")
        original = support.consts.MAX_UPLOAD
        support.consts.MAX_UPLOAD = 8  # bytes -- keep the test payload tiny
        try:
            status, body = self.post("/api/upload?name=big.png", body=self.PNG)
        finally:
            support.consts.MAX_UPLOAD = original
        self.assertEqual(status, 400)
        self.assertIn("too large", json.loads(body)["error"])


class PreviewAssetTests(support.ServerCase):

    def test_asset_in_model_serves(self):
        self.install("kitchen-sink.json")
        status, body = self.get("/preview/assets/kitchen.png")
        self.assertEqual(status, 200)
        self.assertEqual(body,
                         (support.FIXTURE_ASSETS_DIR / "kitchen.png").read_bytes())

    def test_asset_not_in_model_is_404(self):
        self.install("kitchen-sink.json")
        self.assertEqual(self.get("/preview/assets/project.json")[0], 404)
        self.assertEqual(self.get("/preview/assets/..%2Fproject.json")[0], 404)

    def test_asset_on_disk_but_not_in_model_is_404(self):
        self.install("kitchen-sink.json")
        (support.paths_mod.ASSETS_DIR / "demo-photo.png").write_bytes(b"x")
        self.assertEqual(self.get("/preview/assets/demo-photo.png")[0], 404)


class ExportRouteTests(support.ServerCase):

    def test_export_post_then_browse(self):
        self.install("demo.json")
        status, body = self.post("/api/export")
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertIn("index.html", j["files"])

        status, page = self.get("/export-view")
        self.assertEqual(status, 200)
        self.assertIn(b"index.html", page)

        status, blob = self.get("/export/index.html")
        self.assertEqual(status, 200)
        self.assertEqual(blob, (support.paths_mod.EXPORT_DIR / "index.html").read_bytes())

    def test_export_zip_route(self):
        self.install("demo.json")
        status, blob = self.get("/api/export/zip")
        self.assertEqual(status, 200)
        self.assertTrue(blob[:2] == b"PK")

    def test_export_traversal_is_404(self):
        self.install("demo.json")
        for rel in ("..%2F..%2Fetc%2Fpasswd", "....//x", "sub/dir/file.txt",
                    # the charset includes ".", so a raw ".." segment passes
                    # EXPORT_REL_RE -- export_rel_ok must reject it explicitly
                    "../secret.txt", "sub/../../secret.txt"):
            status, _ = self.get("/export/" + rel)
            self.assertEqual(status, 404, msg="/export/%s was served" % rel)

    def test_export_nested_paths_are_served(self):
        # regression: EXPORT_REL_RE allowed only ONE directory level, so every
        # collection export path (posts/<slug>/index.html) 404'd here
        from tests.test_collections import _blog
        support.save_model(_blog())
        support.do_export(support.load_model())
        status, body = self.get("/export/posts/hello/index.html")
        self.assertEqual(status, 200, msg="/export/posts/hello/index.html 404 -- nested depth broken")
        self.assertIn(b"<!DOCTYPE html>", body)


class UiRouteTests(support.ServerCase):

    def test_index_served(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<title>Website Builder", body)

class SchemaTests(support.ServerCase):

    def test_schema_endpoint(self):
        self.install("demo.json")
        status, body = self.get("/api/schema")
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertEqual(j["model_version"], 2)
        self.assertEqual(len(j["types"]), 23)  # 16 blocks + 4 containers + form + 2 collections

    def test_schema_is_byte_stable_over_http(self):
        self.install("demo.json")
        _, a = self.get("/api/schema")
        _, b = self.get("/api/schema")
        self.assertEqual(a, b)


class RenderBlocksTests(support.ServerCase):

    def test_renders_v2_nodes(self):
        self.install("demo.json")
        req = {"blocks": [
            {"id": "b_1", "type": "heading", "props": {"text": "Hi", "level": 1}},
            {"id": "b_2", "type": "bogus", "props": {}},
            "not-a-dict",
        ]}
        status, body = self.post("/api/render-blocks", body=json.dumps(req).encode())
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        # edit-mode rendering: every known block comes back wrapped for the
        # canvas bridge (patch-block replaces [data-wb] outerHTML wholesale)
        self.assertEqual(j["html"][0],
                         '<div class="wb" data-wb="b_1" data-wb-type="heading"><h1>Hi</h1></div>')
        self.assertIn("[unknown block: bogus]", j["html"][1])
        self.assertIn("[unknown block]", j["html"][2])

    def test_rejects_bad_requests(self):
        self.install("demo.json")
        self.assertEqual(self.post("/api/render-blocks", body=b"{")[0], 400)
        self.assertEqual(self.post("/api/render-blocks", body=b'{"blocks": "x"}')[0], 400)

    def test_block_sees_the_loaded_model(self):
        """A button whose "to" names a fixture page must render as a real link:
        proof the endpoint renders against the loaded project."""
        self.install("demo.json")
        req = {"blocks": [{"id": "b_1", "type": "button",
                           "props": {"label": "Go", "to": "about"}}]}
        status, body = self.post("/api/render-blocks", body=json.dumps(req).encode())
        j = json.loads(body)
        self.assertIn('href="/preview/about.html"', j["html"][0])


class SecurityTests(support.ServerCase):

    def test_editor_page_carries_csrf_meta(self):
        status, body, _ = self.get_full("/")
        self.assertEqual(status, 200)
        self.assertIn(b'name="wxb-csrf" content="', body)

    def test_missing_csrf_header_is_403(self):
        self.install("demo.json")
        status, _ = self.post_no_csrf("/api/project", body=b"{}")
        self.assertEqual(status, 403)
        status, _ = self.post_no_csrf("/api/export")
        self.assertEqual(status, 403)

    def test_foreign_origin_is_403(self):
        self.install("demo.json")
        model = support.fixture_model("demo.json")
        status, _ = self.post("/api/project",
                              body=json.dumps(model).encode("utf-8"),
                              headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)

    def test_null_origin_is_403(self):
        """What a sandboxed preview frame (opaque origin) sends."""
        self.install("demo.json")
        status, _ = self.post("/api/project", body=b"{}",
                              headers={"Origin": "null"})
        self.assertEqual(status, 403)

    def test_own_origin_passes(self):
        self.install("demo.json")
        model = support.fixture_model("demo.json")
        status, _ = self.post("/api/project",
                              body=json.dumps(model).encode("utf-8"),
                              headers={"Origin": "http://localhost:8000"})
        self.assertEqual(status, 200)

    def test_preview_sandbox_drops_same_origin(self):
        self.install("demo.json")
        _, _, hdrs = self.get_full("/preview/home.html?edit=1")
        csp = hdrs.get("content-security-policy", "")
        self.assertIn("sandbox", csp)
        self.assertNotIn("allow-same-origin", csp)
        for grant in ("allow-forms", "allow-popups", "allow-scripts"):
            self.assertIn(grant, csp)

    def test_editor_runtime_is_served(self):
        self.install("demo.json")
        self.assertEqual(self.get("/preview/editor.css")[0], 200)
        self.assertEqual(self.get("/preview/editor-runtime.js")[0], 200)

    def test_edit_mode_marks_blocks_and_export_strips_it(self):
        self.install("demo.json")
        _, edit_doc = self.get("/preview/home.html?edit=1")
        self.assertIn(b'data-wb="', edit_doc)
        self.assertIn(b"editor-runtime.js", edit_doc)
        _, export_doc = self.get("/preview/home.html?base=export&edit=1")
        self.assertNotIn(b"data-wb=", export_doc)
        self.assertNotIn(b"editor-runtime", export_doc)
        self.assertNotIn(b"contenteditable", export_doc)


class CasHistoryTests(support.ServerCase):

    def _post_model(self, model, rev=..., **kw):
        body = dict(model)
        if rev is not Ellipsis:
            body["__rev"] = rev
        return self.post("/api/project", body=json.dumps(body).encode("utf-8"), **kw)

    def test_save_with_correct_rev_succeeds_and_bumps(self):
        self.install("demo.json")
        model = support.fixture_model("demo.json")
        rev0 = support.store.read_rev()
        status, body = self._post_model(model, rev=rev0)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["rev"], rev0 + 1)
        self.assertEqual(support.store.read_rev(), rev0 + 1)

    def test_save_with_stale_rev_is_409_with_current_model(self):
        self.install("demo.json")
        model = support.fixture_model("demo.json")
        rev0 = support.store.read_rev()
        status, _ = self._post_model(model, rev=rev0)          # wins, rev -> +1
        self.assertEqual(status, 200)
        model["meta"]["name"] = "Second tab edit"
        status, body = self._post_model(model, rev=rev0)       # stale
        self.assertEqual(status, 409)
        j = json.loads(body)
        self.assertTrue(j["conflict"])
        self.assertEqual(j["rev"], rev0 + 1)
        self.assertIsInstance(j["model"], dict)

    def test_history_snapshot_and_restore(self):
        self.install("demo.json")
        model = support.fixture_model("demo.json")
        status, _ = self._post_model(model)
        self.assertEqual(status, 200)
        model["meta"]["name"] = "Changed again"
        self._post_model(model)
        status, body = self.get("/api/history")
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertGreaterEqual(len(j["entries"]), 1)
        first_rev = j["entries"][0]["rev"]
        status, body = self.get("/api/history/%s" % first_rev)
        self.assertEqual(status, 200)
        old_model = json.loads(body)["model"]
        self.assertEqual(old_model["meta"]["name"], model["meta"]["name"].replace("Changed again", "Demo Site")
                             if False else support.fixture_model("demo.json")["meta"]["name"])
        status, body = self.post("/api/restore", body=json.dumps({"rev": first_rev}).encode())
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["ok"])
        self.assertEqual(support.load_model()["meta"]["name"],
                         support.fixture_model("demo.json")["meta"]["name"])

    def test_restore_unknown_rev_is_404(self):
        self.install("demo.json")
        status, _ = self.post("/api/restore", body=json.dumps({"rev": 99999}).encode())
        self.assertEqual(status, 404)

    def test_upload_reports_rev(self):
        self.install("demo.json")
        png = (support.FIXTURE_ASSETS_DIR / "kitchen.png").read_bytes()
        status, body = self.post("/api/upload?name=rev-test.png", body=png)
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertEqual(j["rev"], support.store.read_rev())


class RenderPageTests(support.ServerCase):

    def test_render_page_payload(self):
        self.install("demo.json")
        req = {"key": "home"}
        status, body = self.post("/api/render-page", body=json.dumps(req).encode())
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        # the client's staleness guard needs the key echoed back
        self.assertEqual(j.get("key"), "home")
        # edit-mode wrappers present, header/footer elements present
        self.assertIn('data-wb="', j["html"])
        self.assertIn('<header class="site-header">', j["header"])
        self.assertIn('<footer class="site-footer">', j["footer"])
        # the main html must equal what render_page produces for the same page
        model = support.fixture_model("demo.json")
        from wxb.render.ctx import RenderCtx
        from wxb.render.page import render_page
        doc = render_page(model, "home", "/preview/", True)
        start = doc.index('<main class="content">') + len('<main class="content">')
        end = doc.index("</main>", start)
        self.assertEqual(j["html"], doc[start:end].strip("\n"))

    def test_render_page_unknown_key_404(self):
        self.install("demo.json")
        status, _ = self.post("/api/render-page", body=json.dumps({"key": "ghost"}).encode())
        self.assertEqual(status, 404)

    def test_render_page_requires_csrf(self):
        self.install("demo.json")
        status, _ = self.post_no_csrf("/api/render-page", body=b'{"key":"home"}')
        self.assertEqual(status, 403)
