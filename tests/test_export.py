"""Export pipeline: map safety, atomic-enough writes, zip round trip."""

import io
import zipfile

from tests import support


def _safe_relpath(name):
    if not name or name.startswith("/"):
        return False
    parts = name.split("/")
    return all(p not in ("", ".", "..") and "\\" not in p for p in parts)


class ExportMapTests(support.Sandbox):

    def _map_for(self, name):
        self.install(name)
        model = support.load_model()
        return model, support.build_export_map(model)

    def test_relpaths_are_safe(self):
        for fixture in support.FIXTURES:
            _, mapping = self._map_for(fixture)
            self.assertTrue(mapping, "empty export map for %s" % fixture)
            names = [n for n, _ in mapping]
            self.assertEqual(len(names), len(set(names)), "duplicate export names")
            for n in names:
                self.assertTrue(_safe_relpath(n), "unsafe export relpath: %r" % n)

    def test_map_contains_pages_css_assets(self):
        model, mapping = self._map_for("demo.json")
        names = dict(mapping)
        self.assertIn("index.html", names)          # home -> index.html
        self.assertIn("about.html", names)
        self.assertIn("style.css", names)
        refs = support.referenced_assets(model)
        self.assertEqual(sorted(refs),              # NOT vacuous: the demo
                         ["demo-photo.png",         # fixture references
                          "demo-portrait.png",      # exactly these three
                          "demo-square.png"])
        for asset in sorted(refs):
            self.assertIn("assets/" + asset, names)

    def test_referenced_assets_recurses_into_containers(self):
        # regression: a top-level-only walk silently dropped images nested in
        # section/container/columns/column, so exported sites had broken imgs
        model = support.fixture_model("demo.json")
        model["pages"][0]["blocks"].append({
            "id": "audit-sec", "type": "section", "props": {},
            "children": [{
                "id": "audit-cont", "type": "container", "props": {},
                "children": [{
                    "id": "audit-img", "type": "image",
                    "props": {"asset": "nested-only.png", "alt": "deep"}}]}]})
        self.assertIn("nested-only.png", support.referenced_assets(model))

    def test_referenced_assets_includes_overrides(self):
        model = support.fixture_model("kitchen-sink.json")
        names = support.referenced_assets(model)
        self.assertIn("kitchen.png", names)


class DoExportTests(support.Sandbox):

    def test_writes_exactly_the_map(self):
        self.install("demo.json")
        model = support.load_model()
        res = support.do_export(model)
        self.assertTrue(res["ok"])
        mapping = dict(support.build_export_map(model))
        self.assertEqual(sorted(res["files"]), sorted(mapping))
        for name, data in mapping.items():
            self.assertEqual((support.paths_mod.EXPORT_DIR / name).read_bytes(), data,
                             msg="export/%s bytes differ from the map" % name)

    def test_no_temp_cruft_left_behind(self):
        self.install("demo.json")
        model = support.load_model()
        support.do_export(model)
        support.do_export(model)  # second run over a populated export dir
        leftovers = [p.name for p in support.paths_mod.EXPORT_DIR.iterdir()
                     if "tmp" in p.name]
        self.assertEqual(leftovers, [])
        # the atomic swap stages siblings of export/ -- neither may survive
        parent = support.paths_mod.EXPORT_DIR.parent
        staged = [p.name for p in parent.iterdir()
                  if ".tmp." in p.name or p.name.endswith(".prev")]
        self.assertEqual(staged, [])

    def test_zero_pages_still_writes_style(self):
        model = {"meta": {"name": "Empty"}, "theme": {}, "pages": [],
                 "assets": {}}
        support.save_model(model)
        res = support.do_export(support.load_model())
        self.assertTrue(res["ok"])
        self.assertIn("style.css", res["files"])
        # SEO always adds the static 404 page; no PAGE html is written
        self.assertFalse([p for p in support.paths_mod.EXPORT_DIR.glob("*.html")
                          if p.name != "404.html"])


class ZipTests(support.Sandbox):

    def test_zip_round_trip(self):
        for fixture in support.FIXTURES:
            self.install(fixture)
            model = support.load_model()
            blob = support.make_zip(model)
            mapping = dict(support.build_export_map(model))
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                self.assertEqual(sorted(zf.namelist()), sorted(mapping))
                for name, data in mapping.items():
                    self.assertEqual(zf.read(name), data,
                                     msg="zip member %s differs (%s)" % (name, fixture))