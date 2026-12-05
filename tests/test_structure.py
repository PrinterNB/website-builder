"""Phase 3: structural containers, recursive rendering, depth cap,
per-breakpoint style overrides, schema libraries."""

import copy

from tests import support

from wxb.registry import get
from wxb.registry.schema import build_schema
from wxb.render.ctx import MAX_DEPTH


def _node(type_name, props=None, children=None, style=None):
    n = {"id": support.new_id("b"), "type": type_name, "props": props or {}}
    if children is not None:
        n["children"] = children
    if style is not None:
        n["style"] = style
    return n


def _model(blocks):
    return {"meta": {"name": "S", "language": "en"},
            "theme": {"accent": "#2b59c6", "background": "#fff", "text": "#000",
                      "font": "sans", "content_width": 760},
            "pages": [{"key": "home", "title": "Home", "blocks": blocks}],
            "assets": {}}


class ContainerRenderTests(support.Sandbox):

    def test_nested_containers_render(self):
        model = _model([
            _node("section", {"bg": "#123456", "anchor": "top"}, [
                _node("container", {"width": "wide"}, [
                    _node("columns", {"columns": 2, "gap": 8}, [
                        _node("column", {"grow": 2, "vertical": "middle"}, [
                            _node("heading", {"text": "Left", "level": 2})]),
                        _node("column", {"grow": 1}, [
                            _node("paragraph", {"text": "Right **side**"})]),
                    ]),
                ]),
            ]),
        ])
        html = support.render_page(model, "home", "")
        self.assertIn('<section class="wb-section" style="background:#123456">', html)
        self.assertIn('<a class="wb-anchor-target" id="top"></a>', html)
        self.assertIn('<div class="wb-container wb-container-wide">', html)
        self.assertIn('<div class="wb-columns wb-columns-2 wb-cols-stack" style="gap:8px">', html)
        self.assertIn('<div class="wb-column wb-col-align-middle" style="flex:2">', html)
        self.assertIn("<h2>Left</h2>", html)
        self.assertIn("<strong>side</strong>", html)
        # closing tags balance
        self.assertEqual(html.count("<section"), html.count("</section>"))
        self.assertEqual(html.count('<div class="wb-column"'), 1)
        self.assertEqual(html.count('<div class="wb-column wb-col-align-middle"'), 1)

    def test_container_css_emitted_only_when_used(self):
        plain = _model([_node("divider")])
        css = support.gen_css(plain)
        self.assertNotIn(".wb-columns", css)
        nested = _model([_node("columns", {}, [_node("column")])])
        css2 = support.gen_css(nested)
        self.assertIn(".wb-columns{display:grid}", css2)
        self.assertIn("@media (max-width:480px){.wb-cols-stack{grid-template-columns:1fr}}", css2)

    def test_deep_nesting_chips_without_crash(self):
        # build MAX_DEPTH+30 nested columns
        node = _node("paragraph", {"text": "bottom"})
        for _ in range(MAX_DEPTH + 30):
            node = _node("column", {}, [node])
        model = _model([node])
        html = support.render_page(model, "home", "")  # must not raise RecursionError
        self.assertIsInstance(html, str)

    def test_style_override_classes_and_css(self):
        n = _node("heading", {"text": "Hi", "level": 1},
                  style={"mobile": {"align": "center"}, "tablet": {"align": "left"}})
        model = _model([n])
        html = support.render_page(model, "home", "")
        self.assertIn("wb-%s__mobile-align-center" % n["id"], html)
        self.assertIn("wb-%s__tablet-align-left" % n["id"], html)
        css = support.gen_css(model)
        self.assertIn("@media (max-width:768px){.wb-%s__tablet-align-left{text-align:left}}" % n["id"], css)
        self.assertIn("@media (max-width:480px){.wb-%s__mobile-align-center{text-align:center}}" % n["id"], css)

    def test_style_override_values_are_whitelisted(self):
        n = _node("heading", {"text": "Hi"},
                  style={"mobile": {"align": "center; color:red}", "other": "x"}})
        model = _model([n])
        html = support.render_page(model, "home", "")
        css = support.gen_css(model)
        self.assertNotIn("color:red", css)
        self.assertNotIn("center;", html)


class ContainerValidationTests(support.Sandbox):

    def _errs(self, blocks):
        return support.validate_model(_model(blocks))

    def test_valid_nesting_is_clean(self):
        blocks = [_node("section", {}, [
            _node("container", {}, [
                _node("columns", {}, [_node("column", {}, [_node("paragraph")])]),
            ]),
        ])]
        self.assertEqual(self._errs(blocks), [])

    def test_section_must_be_at_root(self):
        blocks = [_node("section", {}, [_node("section")])]
        self.assertTrue(any("section" in e and "page root" in e for e in self._errs(blocks)))

    def test_column_must_be_inside_columns(self):
        blocks = [_node("column")]
        self.assertTrue(any("column" in e for e in self._errs(blocks)))

    def test_columns_children_must_be_columns(self):
        blocks = [_node("columns", {}, [_node("paragraph")])]
        self.assertTrue(any("must be a column block" in e for e in self._errs(blocks)))

    def test_depth_cap_is_rejected(self):
        node = _node("paragraph")
        for _ in range(MAX_DEPTH + 5):
            node = _node("column", {}, [node])
        # column at root is already an error; wrap legally to reach the depth check
        blocks = [_node("columns", {}, [_node("column", {}, [node])])]
        errs = self._errs(blocks)
        self.assertTrue(any("deeper than" in e for e in errs), errs)


class SchemaLibraryTests(support.Sandbox):

    def test_schema_carries_presets_and_theme_presets(self):
        schema = build_schema()
        self.assertEqual(len(schema["presets"]), 7)
        self.assertEqual(len(schema["theme_presets"]), 5)
        self.assertEqual(len(schema["swatches"]), 6)
        for preset in schema["presets"]:
            self.assertTrue(preset["id"] and preset["name"])
            for b in preset["blocks"]:
                self.assertIn("type", b)
                self.assertIsInstance(b["props"], dict)
                self.assertNotIn("id", b)  # ids are minted at insert time

    def test_schema_carries_full_page_templates(self):
        """Phase 4: FULL_PAGE_TEMPLATES ships in the schema, byte-stable, with
        the same id-less v2 block shape as PRESETS."""
        schema = build_schema()
        templates = schema["templates"]
        self.assertEqual([t["id"] for t in templates], ["landing", "article", "blank"])
        for t in templates:
            self.assertTrue(t["name"])
            self.assertTrue(t["group"])
            self.assertIsInstance(t["blocks"], list)
            for b in t["blocks"]:
                self.assertIn("type", b)
                self.assertIsInstance(b["props"], dict)
                self.assertNotIn("id", b)  # ids are minted at insert time
        # byte-stable across calls (the client caches the schema)
        import json as _json
        self.assertEqual(_json.dumps(schema["templates"], sort_keys=True),
                         _json.dumps(build_schema()["templates"], sort_keys=True))

    def test_every_type_now_carries_fields(self):
        schema = build_schema()
        for t in schema["types"]:
            if t["type"] in ("divider",):
                continue  # genuinely field-less
            self.assertTrue(t["fields"], "%s has no inspector fields" % t["type"])
            for f in t["fields"]:
                self.assertIn(f["kind"], support.__dict__.get("FIELD_KINDS", set()) or
                              {"text", "richtext", "textarea", "enum", "int", "number", "bool",
                               "color", "slug", "url", "asset", "asset_list", "strings",
                               "objects", "link", "raw_html", "raw_css", "json"})

    def test_spec_flags_are_consistent(self):
        for t in support.__dict__.get("all_types", lambda: [])() if False else []:
            pass
        for type_name in ("section", "container", "columns", "column"):
            spec = get(type_name)
            self.assertTrue(spec.container, type_name)
        self.assertFalse(get("column").nestable)
        self.assertFalse(get("section").nestable)
        self.assertEqual(get("columns").child_kinds, ("column",))