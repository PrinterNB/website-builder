"""Registry completeness: every type is fully specified, defaults validate,
the schema is byte-stable."""

import json

from tests import support

from wxb.registry import REGISTRY, all_types, get
from wxb.registry.spec import FIELD_KINDS

EXPECTED_TYPES = {
    "heading", "paragraph", "image", "button", "image_button", "divider",
    "quote", "contact_card", "social_links", "custom_html", "strip",
    "gallery", "box", "list", "video", "anchor",
    # Phase 3 structural containers
    "section", "container", "columns", "column",
    # Phase 5
    "form", "collection_list", "collection_item",
}


class RegistryCompletenessTests(support.Sandbox):

    def test_all_16_types_registered(self):
        self.assertEqual(set(all_types()), EXPECTED_TYPES)

    def test_every_spec_is_fully_populated(self):
        for t in all_types():
            s = get(t)
            self.assertIsNotNone(s.render, "%s has no renderer" % t)
            self.assertTrue(s.label, "%s has no label" % t)
            self.assertTrue(s.icon, "%s has no icon" % t)
            self.assertTrue(s.group, "%s has no group" % t)
            self.assertIsInstance(s.order, int)

    def test_every_field_kind_is_known(self):
        for t in all_types():
            for f in get(t).fields:
                self.assertIn(f.kind, FIELD_KINDS,
                              "%s.%s uses unknown kind %r" % (t, f.key, f.kind))

    def test_schema_is_byte_stable(self):
        a = json.dumps(support.build_schema(), sort_keys=True)
        b = json.dumps(support.build_schema(), sort_keys=True)
        self.assertEqual(a, b)

    def test_schema_covers_every_type(self):
        schema = support.build_schema()
        schema_types = {t["type"] for t in schema["types"]}
        self.assertEqual(schema_types, EXPECTED_TYPES)
        for t in schema["types"]:
            for key in ("label", "icon", "group", "order"):
                self.assertIn(key, t)

    def test_labels_match_the_pre_split_client_labels(self):
        # TYPE_LABELS from the old app.js -- the schema must not rename anything
        expected = {
            "heading": "Heading", "paragraph": "Paragraph", "image": "Image",
            "button": "Button", "image_button": "Photo button", "strip": "Strip",
            "divider": "Divider", "quote": "Quote", "box": "Box",
            "gallery": "Gallery", "video": "Video", "list": "List",
            "anchor": "Anchor", "custom_html": "Custom HTML",
            "social_links": "Social links", "contact_card": "Contact card",
            "section": "Section", "container": "Container",
            "columns": "Columns", "column": "Column",
            # Phase 5
            "form": "Form", "collection_list": "Collection list",
            "collection_item": "Collection item",
        }
        schema = support.build_schema()
        for t in schema["types"]:
            self.assertEqual(t["label"], expected[t["type"]],
                             "label drift for %s" % t["type"])


class DefaultBlockTests(support.Sandbox):

    def test_defaults_validate_clean_on_an_empty_model(self):
        model = {"theme": {"accent": "#2b59c6", "background": "#f7f6f3",
                           "text": "#1d2430", "font": "sans", "content_width": 760},
                 "pages": [], "assets": {}}
        for t in sorted(EXPECTED_TYPES):
            node = support.default_block(t, model)
            self.assertEqual(node["type"], t)
            self.assertTrue(node["id"].startswith("b_"))
            # placement rules: a column is only legal inside a columns block
            if t == "column":
                node = {"id": support.new_id("b"), "type": "columns",
                        "props": {"columns": 2}, "children": [node]}
            model["pages"] = [{"key": "home", "title": "Home", "blocks": [node]}]
            errors = support.validate_model(model)
            self.assertEqual(errors, [], "default %s block does not validate: %s" % (t, errors))

    def test_sentinels_resolve(self):
        model = {"pages": [{"key": "about"}], "assets": {"a.png": {}, "b.png": {}, "c.png": {}, "d.png": {}}}
        para = support.default_block("paragraph", model)
        self.assertIn("(to:about)", para["props"]["text"])
        img = support.default_block("image", model)
        self.assertEqual(img["props"]["asset"], "a.png")
        gal = support.default_block("gallery", model)
        self.assertEqual(len(gal["props"]["assets"]), 3)
        btn = support.default_block("button", model)
        self.assertEqual(btn["props"]["to"], "about")

    def test_sentinel_fallbacks_on_empty_model(self):
        btn = support.default_block("button", {"pages": [], "assets": {}})
        self.assertEqual(btn["props"]["to"], "home")
        img = support.default_block("image", {"pages": [], "assets": {}})
        self.assertEqual(img["props"]["asset"], "")

    def test_defaults_are_independent_copies(self):
        a = support.default_block("box", {})
        a["props"]["lines"].append("mutated")
        b = support.default_block("box", {})
        self.assertEqual(b["props"]["lines"], ["First line", "Second line"])