"""project.json load/save: round trip, atomicity, seeding, (post-split) cache."""

import json
import os

from tests import support


class StoreTests(support.Sandbox):

    def test_save_load_round_trip(self):
        self.install("demo.json")
        model = support.load_model()
        model["meta"]["name"] = "Round Tripped"
        support.save_model(model)
        self.assertEqual(support.load_model(), model)

    def test_save_is_atomic_no_tmp_left(self):
        model = {"pages": [{"key": "home", "title": "Home", "blocks": []}]}
        support.save_model(model)
        leftovers = [p.name for p in support.paths_mod.SITE.iterdir() if ".tmp" in p.name]
        self.assertEqual(leftovers, [])

    def test_load_missing_returns_none(self):
        self.assertIsNone(support.load_model())

    def test_load_corrupt_returns_none(self):
        support.paths_mod.SITE.mkdir(parents=True, exist_ok=True)
        support.paths_mod.PROJECT_PATH.write_text("{not json", encoding="utf-8")
        self.assertIsNone(support.load_model())

    def test_seed_creates_valid_blank_site(self):
        support.ensure_seed()
        self.assertTrue(support.paths_mod.PROJECT_PATH.is_file())
        model = support.load_model()
        self.assertIsInstance(model, dict)
        self.assertEqual(support.validate_model(model), [])
        # a new site starts BLANK: one empty home page + header/footer only
        self.assertEqual([p["key"] for p in model["pages"]], ["home"])
        self.assertEqual(model["pages"][0]["blocks"], [])
        self.assertIsInstance(model.get("header"), dict)
        self.assertEqual(list(support.paths_mod.ASSETS_DIR.iterdir()), [],
                         "seeding must not write demo PNGs anymore")
        # seeding is idempotent: a second run must not clobber the project
        support.paths_mod.PROJECT_PATH.write_text("KEEP", encoding="utf-8")
        support.ensure_seed()
        self.assertEqual(support.paths_mod.PROJECT_PATH.read_text(), "KEEP")


class CacheTests(support.Sandbox):
    """The mtime-keyed load cache must never serve stale bytes."""

    def _invalidate(self):
        support.invalidate_cache()

    def test_cache_sees_external_rewrite(self):
        self.install("demo.json")
        first = support.load_model()
        second = support.load_model()
        self.assertEqual(first, second)

        model = support.fixture_model("demo.json")
        model["meta"]["name"] = "Rewritten Externally"
        blob = json.dumps(model, indent=2).encode("utf-8")
        support.paths_mod.PROJECT_PATH.write_bytes(blob)
        os.utime(str(support.paths_mod.PROJECT_PATH), ns=(10**18, 10**18))  # force mtime change
        self._invalidate()
        self.assertEqual(support.load_model()["meta"]["name"], "Rewritten Externally")

    def test_cache_deleted_file_returns_none(self):
        self.install("demo.json")
        self.assertIsInstance(support.load_model(), dict)
        support.paths_mod.PROJECT_PATH.unlink()
        self._invalidate()
        self.assertIsNone(support.load_model())