"""validate_model: the seeded demo is clean; crafted breakages are caught."""

import copy
import json

from tests import support


class ValidateModelTests(support.Sandbox):

    def _base(self):
        self.install("demo.json")
        return support.fixture_model("demo.json")

    def test_demo_validates_clean(self):
        self.assertEqual(support.validate_model(self._base()), [])

    def test_root_must_be_object(self):
        self.assertEqual(support.validate_model([]), ["root must be a JSON object"])

    def test_pages_must_be_nonempty(self):
        m = self._base()
        m["pages"] = []
        self.assertTrue(any("pages" in e for e in support.validate_model(m)))

    def test_duplicate_page_keys(self):
        m = self._base()
        m["pages"].append(copy.deepcopy(m["pages"][0]))
        self.assertTrue(any("duplicate page key" in e for e in support.validate_model(m)))

    def test_bad_page_key(self):
        m = self._base()
        m["pages"][0]["key"] = "Not A Key!"
        self.assertTrue(any("key must match" in e for e in support.validate_model(m)))

    def test_bad_page_slug(self):
        # slug lands in export relpaths -- traversal-shaped slugs must be
        # rejected at validation, not just at export time
        m = self._base()
        m["pages"][0]["slug"] = "../../PWNED"
        self.assertTrue(any("slug must match" in e for e in support.validate_model(m)))
        m["pages"][0]["slug"] = "Meet Me"
        self.assertTrue(any("slug must match" in e for e in support.validate_model(m)))
        m["pages"][0]["slug"] = "meet-me"      # legal
        m["pages"][1]["slug"] = ""             # empty = fall back to key
        self.assertFalse([e for e in support.validate_model(m) if "slug" in e])

    def test_theme_requirements(self):
        m = self._base()
        del m["theme"]["font"]
        m["theme"]["font"] = "comic"
        m["theme"]["content_width"] = 10
        errs = support.validate_model(m)
        self.assertTrue(any("theme.font" in e for e in errs))
        self.assertTrue(any("content_width" in e for e in errs))

    def test_button_needs_label_and_target(self):
        m = self._base()
        m["header"]["buttons"] = [{"to": "home"}, {"label": "x"}, "nope"]
        errs = support.validate_model(m)
        self.assertEqual(sum("needs a label" in e for e in errs), 1)
        self.assertEqual(sum("needs a link target" in e for e in errs), 1)
        self.assertEqual(sum("must be an object" in e for e in errs), 1)

    def test_bad_button_anchor(self):
        m = self._base()
        m["header"]["buttons"] = [{"label": "x", "to": "home", "anchor": "BAD"}]
        self.assertTrue(any("anchor must match" in e for e in support.validate_model(m)))

    def test_strip_and_gallery_and_box_and_list_and_video_and_anchor(self):
        m = self._base()
        m["pages"][0]["blocks"] = [
            {"type": "strip", "bg": "red"},
            {"type": "gallery", "assets": ["ghost.png"], "columns": 7},
            {"type": "box", "variant": "sparkle"},
            {"type": "list", "ordered": "yes"},
            {"type": "video", "url": "javascript:x"},
            {"type": "anchor", "name": "Bad"},
        ]
        errs = support.validate_model(m)
        self.assertTrue(any(".bg must be" in e for e in errs))
        self.assertTrue(any("not in model.assets" in e for e in errs))
        self.assertTrue(any("columns must be" in e for e in errs))
        self.assertTrue(any("variant must be" in e for e in errs))
        self.assertTrue(any("ordered must be" in e for e in errs))
        self.assertTrue(any(".url must be" in e for e in errs))
        self.assertTrue(any(".name must match" in e for e in errs))

    def test_designs_validation(self):
        m = self._base()
        m["designs"] = [{"name": ""}, "nope", {"name": "ok", "blocks": [{"type": "divider"}]}]
        errs = support.validate_model(m)
        self.assertTrue(any("designs[0].name" in e for e in errs))
        self.assertTrue(any("designs[1] must be an object" in e for e in errs))

    def test_asset_keys_validated(self):
        m = self._base()
        m["assets"]["bad key!.png"] = {}
        self.assertTrue(any("asset key invalid" in e for e in support.validate_model(m)))

    def test_unknown_block_types_stay_lenient(self):
        m = self._base()
        m["pages"][0]["blocks"] = [{"type": "future_widget", "anything": [1, 2]}]
        self.assertEqual(support.validate_model(m), [])

    def test_json_round_trip_of_errors_is_stable(self):
        m = self._base()
        m["pages"][0]["blocks"] = "not-a-list"
        e1 = support.validate_model(m)
        e2 = support.validate_model(json.loads(json.dumps(m)))
        self.assertEqual(e1, e2)
        self.assertTrue(e1)