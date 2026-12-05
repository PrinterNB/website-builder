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
        self.assertEqual(json.loads(body), {"ok": True})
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
        for rel in ("..%2F..%2Fetc%2Fpasswd", "....//x", "sub/dir/file.txt"):
            status, _ = self.get("/export/" + rel)
            self.assertEqual(status, 404, msg="/export/%s was served" % rel)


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
        self.assertEqual(len(j["types"]), 16)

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
        self.assertEqual(j["html"][0], "<h1>Hi</h1>")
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
