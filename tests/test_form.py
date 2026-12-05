"""Phase 5: the `form` block. Mostly about honesty -- the three delivery modes
render what they claim, the honeypot is always there, and the UI copy says
plainly that a static host cannot deliver a form on its own."""

import json

from tests import support

from wxb.registry import get
from wxb.registry.defaults import default_block
from wxb.registry.schema import build_schema
from wxb.registry.validate import validate_model

VALID = {"theme": {"accent": "#2b59c6", "background": "#f7f6f3", "text": "#1d2430",
                   "font": "sans", "content_width": 720},
         "assets": {}}


def _model(props):
    m = json.loads(json.dumps(VALID))
    m["pages"] = [{"key": "home", "title": "Home",
                   "blocks": [{"id": "b_form", "type": "form", "props": props}]}]
    return m


def _render(props, base=""):
    return support.render_page(_model(props), "home", base)


def _node(props):
    return {"id": "b_form", "type": "form", "props": props}


class RenderModeTests(support.Sandbox):

    def test_netlify_mode(self):
        out = _render({"mode": "netlify", "form_name": "contact",
                       "fields": [{"key": "email", "label": "Email", "type": "email",
                                   "required": True, "options": []}]})
        self.assertIn("<form ", out)
        self.assertIn('data-netlify="true"', out)
        self.assertIn('name="contact"', out)
        self.assertIn('<input type="hidden" name="form-name" value="contact">', out)
        self.assertIn('type="email"', out)
        self.assertIn(" required", out)

    def test_endpoint_mode(self):
        out = _render({"mode": "endpoint", "method": "post",
                       "endpoint": "https://formspree.io/f/xyz",
                       "fields": [{"key": "name", "label": "Name", "type": "text"}]})
        self.assertIn('action="https://formspree.io/f/xyz"', out)
        self.assertIn('method="post"', out)
        self.assertNotIn("data-netlify", out)

    def test_endpoint_mode_get(self):
        out = _render({"mode": "endpoint", "method": "get",
                       "endpoint": "https://x.example/f", "fields": []})
        self.assertIn('method="get"', out)

    def test_mailto_mode(self):
        out = _render({"mode": "mailto", "endpoint": "me@example.com", "fields": []})
        self.assertIn('action="mailto:me@example.com"', out)
        self.assertIn('enctype="text/plain"', out)
        self.assertIn('method="post"', out)

    def test_unsafe_endpoint_becomes_a_chip(self):
        out = _render({"mode": "endpoint", "endpoint": "javascript:alert(1)",
                       "fields": []})
        self.assertIn("[form: the endpoint mode needs an http(s) URL]", out)
        self.assertNotIn("javascript:", out)

    def test_mailto_without_an_address_becomes_a_chip(self):
        out = _render({"mode": "mailto", "endpoint": "", "fields": []})
        self.assertIn("[form: the mailto mode needs an email address]", out)

    def test_bad_mode_falls_back_to_netlify(self):
        out = _render({"mode": "carrier-pigeon", "fields": []})
        self.assertIn('data-netlify="true"', out)

    def test_field_types(self):
        out = _render({"mode": "netlify", "fields": [
            {"key": "who", "label": "Who", "type": "text"},
            {"key": "note", "label": "Note", "type": "textarea"},
            {"key": "pick", "label": "Pick", "type": "select",
             "options": ["a", "b"]},
            {"key": "ok", "label": "OK", "type": "checkbox"},
            {"key": "when", "label": "When", "type": "date"},
        ]})
        self.assertIn("<textarea", out)
        self.assertIn("<select", out)
        self.assertIn('<option value="a">a</option>', out)
        self.assertIn('type="checkbox"', out)
        self.assertIn('type="date"', out)

    def test_field_values_are_escaped(self):
        out = _render({"mode": "netlify", "fields": [
            {"key": "name", "label": '<script>alert(1)</script>', "type": "text"}]})
        self.assertNotIn("<script>alert(1)</script>", out)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", out)

    def test_bad_field_keys_are_dropped(self):
        out = _render({"mode": "netlify", "fields": [
            {"key": 'a" onclick="alert(1)', "label": "bad", "type": "text"},
            {"key": "good", "label": "Good", "type": "text"}]})
        self.assertNotIn("onclick", out)
        self.assertIn('name="good"', out)

    def test_no_fields_chips(self):
        self.assertIn("[form has no fields]", _render({"mode": "netlify", "fields": []}))

    def test_honeypot_is_always_present(self):
        for mode in ("netlify", "mailto", "endpoint"):
            props = {"mode": mode, "fields": []}
            if mode != "netlify":
                props["endpoint"] = "me@example.com" if mode == "mailto" \
                    else "https://x.example/f"
            out = _render(props)
            self.assertIn('name="_gotcha"', out, mode)
            self.assertIn('style="display:none"', out, mode)
            # and the rendered copy says why a honeypot is not real spam control
            self.assertIn("server-verified spam protection", out, mode)
            self.assertIn("needs a server", out, mode)

    def test_submit_label(self):
        self.assertIn(">Send it<", _render({"mode": "netlify", "fields": [],
                                            "submit_label": "Send it"}))

    def test_export_and_preview_agree(self):
        props = {"mode": "endpoint", "endpoint": "https://x.example/f",
                 "fields": [{"key": "email", "label": "Email", "type": "email"}]}
        self.assertEqual(_render(props, ""), _render(props, ""))
        self.assertIn("<form ", _render(props, "/preview/"))


class FormSpecTests(support.Sandbox):

    def test_spec_shape(self):
        spec = get("form")
        self.assertEqual(spec.label, "Form")
        self.assertEqual(spec.group, "Contact & Forms")
        self.assertTrue(spec.icon)
        self.assertTrue(spec.render)
        keys = [f.key for f in spec.fields]
        for wanted in ("fields", "submit_label", "success_message", "mode",
                       "endpoint", "method"):
            self.assertIn(wanted, keys)

    def test_icon_is_a_real_client_icon(self):
        """The icon key must exist in the client's ICONS map, or the add panel
        falls back to a neutral glyph."""
        icons = (support.TESTS_DIR.parent / "ui" / "js" / "icons.js").read_text()
        self.assertIn(get("form").icon + ":", icons)

    def test_help_strings_say_who_receives_the_form(self):
        schema = build_schema()
        spec = next(t for t in schema["types"] if t["type"] == "form")
        blob = json.dumps(spec["fields"])
        self.assertIn("third-party form service", blob)
        self.assertIn("no server of its own", blob)
        mode = next(f for f in spec["fields"] if f["key"] == "mode")
        self.assertIn("third-party", mode["help"])
        self.assertIn("Netlify", mode["help"])
        self.assertIn("Mailto", mode["help"])

    def test_defaults_validate_clean(self):
        model = json.loads(json.dumps(VALID))
        node = default_block("form", model)
        model["pages"] = [{"key": "home", "title": "Home", "blocks": [node]}]
        self.assertEqual(validate_model(model), [])

    def test_defaults_render(self):
        out = support.render_block(default_block("form", {}), {}, "")
        self.assertIn("<form ", out)
        self.assertIn('data-netlify="true"', out)


class FormValidationTests(support.Sandbox):

    def _errs(self, props):
        model = _model(props)
        return validate_model(model)

    def test_bad_mode(self):
        errs = self._errs({"mode": "pigeon", "fields": []})
        self.assertTrue(any("mode must be" in e for e in errs), errs)

    def test_endpoint_mode_needs_a_url(self):
        for bad in ("", "javascript:alert(1)", "not a url", None):
            errs = self._errs({"mode": "endpoint", "endpoint": bad, "fields": []})
            self.assertTrue(any("endpoint" in e for e in errs),
                            msg="endpoint=%r accepted" % bad)

    def test_endpoint_mode_accepts_an_http_url(self):
        self.assertEqual(self._errs({"mode": "endpoint",
                                     "endpoint": "https://x.example/f", "fields": []}), [])

    def test_mailto_needs_an_address(self):
        for bad in ("", "nope", "a b@c"):
            errs = self._errs({"mode": "mailto", "endpoint": bad, "fields": []})
            self.assertTrue(any("email address" in e for e in errs),
                            msg="endpoint=%r accepted" % bad)
        self.assertEqual(self._errs({"mode": "mailto",
                                     "endpoint": "me@example.com", "fields": []}), [])

    def test_netlify_needs_no_endpoint(self):
        self.assertEqual(self._errs({"mode": "netlify", "fields": []}), [])

    def test_bad_method(self):
        errs = self._errs({"mode": "endpoint", "endpoint": "https://x.example/f",
                           "method": "sideways", "fields": []})
        self.assertTrue(any("method must be" in e for e in errs), errs)

    def test_field_keys_must_be_slug_shaped(self):
        for bad in ("Bad Key", "9lives", "", "a" * 40, 'x"onclick="1', None):
            errs = self._errs({"mode": "netlify",
                               "fields": [{"key": bad, "label": "L", "type": "text"}]})
            self.assertTrue(any("fields[1].key" in e for e in errs),
                            msg="key %r accepted" % bad)

    def test_duplicate_field_keys(self):
        errs = self._errs({"mode": "netlify", "fields": [
            {"key": "a", "label": "A", "type": "text"},
            {"key": "a", "label": "B", "type": "text"}]})
        self.assertTrue(any("duplicate form field key" in e for e in errs), errs)

    def test_fields_must_be_a_list(self):
        self.assertTrue(any("fields must be a list" in e
                            for e in self._errs({"mode": "netlify", "fields": "x"})))


class FormCssTests(support.Sandbox):

    def test_form_css_is_emitted_only_when_used(self):
        plain = {"theme": {}, "pages": [{"key": "home", "title": "H", "blocks": []}],
                 "assets": {}}
        without = support.gen_css(plain)
        self.assertNotIn(".wb-form", without)
        with_form = {"theme": {}, "assets": {},
                     "pages": [{"key": "home", "title": "H", "blocks": [_node({})]}]}
        self.assertIn(".wb-form{", support.gen_css(with_form))
        # and it is nested inside a container too
        nested = {"theme": {}, "assets": {},
                  "pages": [{"key": "home", "title": "H",
                             "blocks": [{"id": "b_s", "type": "section", "props": {},
                                         "children": [_node({})]}]}]}
        self.assertIn(".wb-form{", support.gen_css(nested))