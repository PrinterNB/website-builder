"""Phase 5: `.wxb` bundles (build / safe import / routes) and `--site`
relocation. Import is the dangerous half of a zip format, so most of this file
is about what a hostile bundle must NOT be able to do."""

import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from tests import support

from wxb import MODEL_VERSION, paths
from wxb.export import bundle as bundle_mod


def _zip_bytes(members):
    """An arbitrary zip: {name: bytes}. Used to forge hostile bundles."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _manifest(files=None, **over):
    m = {"format": "wxb", "format_version": 1, "model_version": MODEL_VERSION,
         "name": "Forged", "created": "2026-01-01T00:00:00+00:00",
         "generator": "test", "files": files or {}}
    m.update(over)
    return m


class BuildBundleTests(support.Sandbox):

    def setUp(self):
        super().setUp()
        self.install("demo.json")
        self.model = support.load_model()

    def test_round_trip_into_a_fresh_site(self):
        blob = bundle_mod.build_bundle(self.model)
        other = Path(tempfile.mkdtemp(prefix="wxb-bundle-"))
        try:
            saved = paths.current()
            try:
                paths.configure(other / "site")
                paths.SITE.mkdir(parents=True, exist_ok=True)
                res = bundle_mod.import_bundle(blob)
                self.assertTrue(res["ok"])
                self.assertEqual(res["mode"], "replace")
                self.assertEqual(res["pages"], len(self.model["pages"]))
                self.assertEqual(support.load_model(), self.model)
                for name in self.model["assets"]:
                    self.assertTrue((paths.ASSETS_DIR / name).is_file(), name)
            finally:
                for attr, val in saved.items():
                    setattr(paths, attr, val)
                support.invalidate_cache()
        finally:
            shutil.rmtree(str(other), ignore_errors=True)

    def test_manifest_shape_and_checksums(self):
        blob = bundle_mod.build_bundle(self.model)
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            names = zf.namelist()
            self.assertIn("manifest.json", names)
            self.assertIn("project.json", names)
            self.assertIn("README.txt", names)
            for name in self.model["assets"]:
                self.assertIn("assets/" + name, names)
            manifest = json.loads(zf.read("manifest.json"))
            self.assertEqual(manifest["format"], "wxb")
            self.assertEqual(manifest["format_version"], 1)
            self.assertEqual(manifest["model_version"], MODEL_VERSION)
            self.assertEqual(manifest["name"], self.model["meta"]["name"])
            self.assertTrue(manifest["created"])
            self.assertIn("wxb", manifest["generator"])
            for rel, want in manifest["files"].items():
                self.assertTrue(want.startswith("sha256:"), rel)
                import hashlib
                self.assertEqual(want, "sha256:" + hashlib.sha256(zf.read(rel)).hexdigest(),
                                 msg="checksum wrong for %s" % rel)

    def test_is_deterministic_apart_from_the_timestamp(self):
        a = json.loads(zipfile.ZipFile(io.BytesIO(
            bundle_mod.build_bundle(self.model))).read("manifest.json"))
        b = json.loads(zipfile.ZipFile(io.BytesIO(
            bundle_mod.build_bundle(self.model))).read("manifest.json"))
        a.pop("created"), b.pop("created")
        self.assertEqual(a, b)

    def test_slug_for(self):
        self.assertEqual(bundle_mod.slug_for("My Site!"), "my-site")
        self.assertEqual(bundle_mod.slug_for(""), "site")
        self.assertEqual(bundle_mod.slug_for("///"), "site")
        self.assertLessEqual(len(bundle_mod.slug_for("x" * 90)), 40)


class RefusedBundleTests(support.Sandbox):

    def setUp(self):
        super().setUp()
        self.install("demo.json")

    def _refused(self, blob, needle=None):
        with self.assertRaises(bundle_mod.BundleError) as cm:
            bundle_mod.import_bundle(blob)
        if needle:
            self.assertIn(needle, str(cm.exception))
        # nothing may have been swapped in, and no staging dir may be left over
        self.assertEqual([p.name for p in paths.SITE.parent.iterdir()
                          if ".incoming." in p.name], [])
        return str(cm.exception)

    def test_not_a_zip(self):
        self._refused(b"definitely not a zip", "not a zip")

    def test_empty_bundle(self):
        self._refused(b"", "empty")

    def test_missing_manifest(self):
        self._refused(_zip_bytes({"project.json": b"{}"}), "manifest.json")

    def test_wrong_format(self):
        blob = _zip_bytes({"manifest.json": json.dumps(
            _manifest(format="somethingelse")).encode()})
        self._refused(blob, "not a wxb bundle")

    def test_wrong_format_version(self):
        blob = _zip_bytes({"manifest.json": json.dumps(_manifest(format_version=99)).encode()})
        self._refused(blob, "format_version")

    def test_too_new_model_version_is_refused(self):
        blob = _zip_bytes({"manifest.json": json.dumps(
            _manifest(model_version=MODEL_VERSION + 1)).encode()})
        self._refused(blob, "NEWER builder")

    def test_path_traversal_member_is_rejected(self):
        good = bundle_mod.build_bundle(support.load_model())
        members = {n: zipfile.ZipFile(io.BytesIO(good)).read(n)
                   for n in zipfile.ZipFile(io.BytesIO(good)).namelist()}
        members["../escaped.txt"] = b"owned"
        self._refused(_zip_bytes(members), "unsafe bundle member name")

    def test_absolute_member_is_rejected(self):
        manifest = json.dumps(_manifest()).encode()
        self._refused(_zip_bytes({"manifest.json": manifest,
                                  "/etc/passwd": b"x"}), "unsafe bundle member name")

    def test_corrupt_member_fails_the_checksum(self):
        good = zipfile.ZipFile(io.BytesIO(bundle_mod.build_bundle(support.load_model())))
        manifest = json.loads(good.read("manifest.json"))
        members = {n: good.read(n) for n in good.namelist()}
        members["project.json"] = members["project.json"].replace(b"Demo Site", b"Hacked Site")
        self._refused(_zip_bytes(members), "checksum mismatch")

    def test_missing_listed_file_is_refused(self):
        good = zipfile.ZipFile(io.BytesIO(bundle_mod.build_bundle(support.load_model())))
        members = {n: good.read(n) for n in good.namelist() if n != "project.json"}
        self._refused(_zip_bytes(members), "missing project.json")

    def test_invalid_project_is_refused(self):
        good = zipfile.ZipFile(io.BytesIO(bundle_mod.build_bundle(support.load_model())))
        members = {n: good.read(n) for n in good.namelist()}
        bad = json.loads(members["project.json"])
        bad["pages"] = []
        members["project.json"] = json.dumps(bad).encode()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in members.items():
                zf.writestr(name, data)
        # rebuild a matching manifest so the checksum gate is passed first
        import hashlib
        manifest = json.loads(members["manifest.json"])
        manifest["files"]["project.json"] = "sha256:" + hashlib.sha256(
            members["project.json"]).hexdigest()
        members["manifest.json"] = json.dumps(manifest).encode()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, data in members.items():
                zf.writestr(name, data)
        self._refused(buf.getvalue(), "invalid")

    def test_oversized_member_is_refused(self):
        original = bundle_mod.MAX_UNCOMPRESSED
        bundle_mod.MAX_UNCOMPRESSED = 512
        try:
            blob = bundle_mod.build_bundle(support.load_model())
            # "unpacks past 512": with the cap this low the manifest read
            # (_read_bounded) trips before extraction does
            self._refused(blob, "unpacks past 512")
        finally:
            bundle_mod.MAX_UNCOMPRESSED = original

    def test_too_many_members_is_refused(self):
        original = bundle_mod.MAX_MEMBERS
        bundle_mod.MAX_MEMBERS = 3
        try:
            self._refused(bundle_mod.build_bundle(support.load_model()), "members")
        finally:
            bundle_mod.MAX_MEMBERS = original

    def test_unknown_mode_is_refused(self):
        blob = bundle_mod.build_bundle(support.load_model())
        with self.assertRaises(bundle_mod.BundleError):
            bundle_mod.import_bundle(blob, mode="sideways")

    def test_no_prev_generation_is_left_on_a_refusal(self):
        before = paths.site_prev_dirs()
        self._refused(b"not a zip")
        self.assertEqual(paths.site_prev_dirs(), before)


class BundleInfoTests(support.Sandbox):

    def test_info_never_imports(self):
        self.install("demo.json")
        blob = bundle_mod.build_bundle(support.load_model())
        site_before = paths.SITE
        info = bundle_mod.bundle_info(blob)
        self.assertTrue(info["ok"])
        self.assertEqual(info["name"], "Demo Site")
        self.assertEqual(info["pages"], 2)
        self.assertEqual(info["assets"], len(support.load_model()["assets"]))
        self.assertEqual(info["model_version"], MODEL_VERSION)
        self.assertEqual(info["warnings"], [])
        self.assertEqual(paths.SITE, site_before)
        self.assertEqual(paths.site_prev_dirs(), [])

    def test_info_warns_about_a_newer_bundle(self):
        blob = _zip_bytes({"manifest.json": json.dumps(
            _manifest(model_version=MODEL_VERSION + 5)).encode()})
        info = bundle_mod.bundle_info(blob)
        self.assertTrue(info["warnings"])
        self.assertIn("NEWER", info["warnings"][0])


class SwapTests(support.Sandbox):
    """The atomic swap: one previous generation, never zero, never two."""

    def setUp(self):
        super().setUp()
        self.install("demo.json")
        self.model = support.load_model()

    def test_swap_keeps_exactly_one_previous_generation(self):
        for _ in range(3):
            blob = bundle_mod.build_bundle(self.model)
            bundle_mod.import_bundle(blob)
            prevs = paths.site_prev_dirs()
            self.assertLessEqual(len(prevs), 1)
        self.assertEqual(len(paths.site_prev_dirs()), 1)
        # the live site is the imported one, and the .prev holds the same model
        self.assertEqual(support.load_model(), self.model)
        prev = paths.site_prev_dirs()[0]
        self.assertTrue((prev / "project.json").is_file())

    def test_import_leaves_no_incoming_dir_and_no_manifest_inside_site(self):
        bundle_mod.import_bundle(bundle_mod.build_bundle(self.model))
        self.assertFalse((paths.SITE / "manifest.json").exists())
        self.assertFalse((paths.SITE / "README.txt").exists())
        self.assertEqual([p.name for p in paths.SITE.parent.iterdir()
                          if ".incoming." in p.name], [])

    def test_merge_keeps_existing_assets_and_prefixes_collisions(self):
        self.install("demo.json")
        name = sorted(support.load_model()["assets"])[0]
        (paths.ASSETS_DIR / name).write_bytes(b"ORIGINAL CONTENT")

        # a bundle carrying a DIFFERENT file under the same name
        model = json.loads(json.dumps(self.model))
        src = Path(tempfile.mkdtemp(prefix="wxb-assets-"))
        try:
            (src / name).write_bytes(b"NEW CONTENT")
            blob = bundle_mod.build_bundle(model, assets_dir=src)
        finally:
            shutil.rmtree(str(src), ignore_errors=True)
        res = bundle_mod.import_bundle(blob, mode="merge")
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "merge")
        self.assertTrue(any("already existed" in w for w in res["warnings"]))
        self.assertEqual((paths.ASSETS_DIR / name).read_bytes(), b"ORIGINAL CONTENT")
        prefixed = [p.name for p in paths.ASSETS_DIR.iterdir() if p.name != name]
        self.assertEqual([p for p in prefixed if p.endswith(name)],
                         ["demo-site-" + name], prefixed)
        # the renamed asset is in the model too, and no swap happened in merge mode
        self.assertIn("demo-site-" + name, support.load_model()["assets"])
        self.assertEqual(paths.site_prev_dirs(), [])

    def test_merge_appends_assets_that_do_not_collide(self):
        model = json.loads(json.dumps(self.model))
        blob = bundle_mod.build_bundle(model)
        res = bundle_mod.import_bundle(blob, mode="merge")
        self.assertTrue(res["ok"])
        for name in self.model["assets"]:
            self.assertTrue((paths.ASSETS_DIR / name).is_file(), name)
            self.assertIn(name, support.load_model()["assets"])


class SiteRelocationTests(support.Sandbox):
    """`--site DIR` / WXB_SITE: every relocatable path follows, ui/ does not."""

    def setUp(self):
        super().setUp()
        self.other = Path(tempfile.mkdtemp(prefix="wxb-site-"))

    def tearDown(self):
        shutil.rmtree(str(self.other), ignore_errors=True)
        super().tearDown()

    def test_configure_recomputes_every_path(self):
        target = self.other / "my site"
        here, ui = paths.HERE, paths.UI_DIR
        saved = paths.current()
        try:
            paths.configure(target)
            self.assertEqual(paths.SITE, target)
            self.assertEqual(paths.ASSETS_DIR, target / "assets")
            self.assertEqual(paths.PROJECT_PATH, target / "project.json")
            self.assertEqual(paths.HISTORY, target / ".history")
            self.assertEqual(paths.EXPORT_DIR, self.other / "export")
            # ui/ ships with the package and is NEVER relocated
            self.assertEqual(paths.UI_DIR, ui)
            self.assertEqual(paths.HERE, here)
        finally:
            for attr, val in saved.items():
                setattr(paths, attr, val)
            support.invalidate_cache()

    def test_save_load_and_bundle_follow_the_relocation(self):
        target = self.other / "relocated"
        saved = paths.current()
        try:
            paths.configure(target)
            # version 2 + explicit ids: migration is then a no-op, so the
            # round trip is an exact equality rather than "equal modulo ids"
            model = {"version": 2, "meta": {"name": "Relocated"},
                     "theme": {"accent": "#2b59c6", "background": "#f7f6f3",
                               "text": "#1d2430", "font": "sans", "content_width": 720},
                     "pages": [{"id": "p_home", "key": "home", "title": "Home",
                                "blocks": []}],
                     "assets": {}}
            expected = model
            support.save_model(model)
            self.assertTrue((target / "project.json").is_file())
            self.assertFalse((self.root / "site" / "project.json").exists(),
                             "the sandbox site/ must not be written")
            self.assertEqual(support.load_model(), expected)

            blob = bundle_mod.build_bundle(expected)
            self.assertIn("project.json", zipfile.ZipFile(io.BytesIO(blob)).namelist())

            res = bundle_mod.import_bundle(blob)
            self.assertTrue(res["ok"])
            self.assertEqual(support.load_model(), expected)
            self.assertTrue((target / "project.json").is_file())
        finally:
            for attr, val in saved.items():
                setattr(paths, attr, val)
            support.invalidate_cache()

    def test_history_follows_the_relocation(self):
        target = self.other / "hist"
        saved = paths.current()
        try:
            paths.configure(target)
            support.save_model({"pages": [{"key": "home", "title": "H", "blocks": []}]})
            support.save_model({"pages": [{"key": "home", "title": "H2", "blocks": []}]})
            self.assertTrue((target / ".history").is_dir())
            self.assertFalse((self.root / "site" / ".history").exists(),
                             "history must follow the relocation")
            self.assertTrue(support.store.history())
        finally:
            for attr, val in saved.items():
                setattr(paths, attr, val)
            support.invalidate_cache()


class BundleRouteTests(support.ServerCase):

    def test_get_bundle_is_an_attachment(self):
        self.install("demo.json")
        status, body, hdrs = self.get_full("/api/bundle")
        self.assertEqual(status, 200)
        self.assertIn('filename="demo-site.wxb"', hdrs["content-disposition"])
        with zipfile.ZipFile(io.BytesIO(body)) as zf:
            self.assertIn("manifest.json", zf.namelist())

    def test_info_route_does_not_import(self):
        self.install("demo.json")
        blob = bundle_mod.build_bundle(support.load_model())
        status, body = self.post("/api/bundle/info", body=blob)
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertEqual(j["name"], "Demo Site")
        self.assertEqual(paths.site_prev_dirs(), [])

    def test_replace_route_round_trips(self):
        self.install("demo.json")
        blob = bundle_mod.build_bundle(support.load_model())
        status, body = self.post("/api/bundle", body=blob)
        self.assertEqual(status, 200)
        j = json.loads(body)
        self.assertTrue(j["ok"])
        self.assertEqual(j["pages"], 2)
        self.assertEqual(j["mode"], "replace")
        self.assertEqual(support.load_model(), support.fixture_model("demo.json"))

    def test_bad_bundle_is_a_400_not_a_500(self):
        self.install("demo.json")
        status, body = self.post("/api/bundle", body=b"nope")
        self.assertEqual(status, 400)
        self.assertFalse(json.loads(body)["ok"])
        status, body = self.post("/api/bundle/info", body=b"nope")
        self.assertEqual(status, 400)
        self.assertFalse(json.loads(body)["ok"])

    def test_bundle_routes_are_csrf_gated(self):
        self.install("demo.json")
        blob = bundle_mod.build_bundle(support.load_model())
        self.assertEqual(self.post_no_csrf("/api/bundle", body=blob)[0], 403)
        self.assertEqual(self.post_no_csrf("/api/bundle/info", body=blob)[0], 403)

    def test_export_and_bundle_are_independent(self):
        self.install("demo.json")
        self.assertEqual(self.post("/api/export")[0], 200)
        self.assertEqual(self.get("/api/bundle")[0], 200)