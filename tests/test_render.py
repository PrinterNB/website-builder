"""Renderer safety: escaping, chips instead of crashes, URL policy."""

import json

from tests import support


class SafeUrlTests(support.Sandbox):

    def test_allowed(self):
        self.assertEqual(support.safe_url("https://x.example/a"), "https://x.example/a")
        self.assertEqual(support.safe_url("http://x.example"), "http://x.example")
        self.assertEqual(support.safe_url("mailto:a@b.c"), "mailto:a@b.c")

    def test_rejected(self):
        for bad in ("javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,x",
                    "file:///etc/passwd", "", None, "vbscript:x"):
            self.assertIsNone(support.safe_url(bad), msg="safe_url accepted %r" % bad)


class RenderSafetyTests(support.Sandbox):

    def setUp(self):
        super().setUp()
        self.install("kitchen-sink.json")
        self.model = support.fixture_model("kitchen-sink.json")

    def test_text_probes_are_escaped(self):
        home = support.render_page(self.model, "home", "")
        about = support.render_page(self.model, "about", "")
        both = home + about
        # heading/meta probes: never raw markup from a text field
        self.assertNotIn("<script>alert(1)</script>", both)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", both)
        self.assertNotIn("<img src=x onerror=alert(1)>", both)
        self.assertIn("&lt;img", both)
        # the site-name probe is escaped inside <title>
        self.assertIn("Kitchen Sink &lt;script&gt;", both)

    def test_javascript_urls_never_become_href(self):
        home = support.render_page(self.model, "home", "")
        self.assertNotIn('href="javascript:', home)

    def test_broken_links_render_chips(self):
        home = support.render_page(self.model, "home", "")
        self.assertIn("[Broken link: nope]", home)      # header button to:nope
        self.assertIn("[Broken link: missing]", home)   # paragraph [y](to:missing)
        self.assertIn("[Broken link: (no target)]", home)  # button without target
        self.assertIn("[missing image: missing.png]", home)

    def test_unknown_block_chips(self):
        out = support.render_block({"type": "mystery_block"}, self.model, "")
        self.assertIn("[unknown block: mystery_block]", out)

    def test_non_dict_block_chips(self):
        self.assertIn("[unknown block]", support.render_block("nope", self.model, ""))
        self.assertIn("[unknown block]", support.render_block(None, self.model, ""))

    def test_raising_renderer_chips(self):
        from dataclasses import replace
        from wxb.registry import REGISTRY, get
        def boom(node, ctx):
            raise RuntimeError("synthetic renderer failure")
        spec = get("heading")
        REGISTRY["heading"] = replace(spec, render=boom)
        try:
            out = support.render_block({"id": "b_x", "type": "heading",
                                        "props": {"text": "x"}}, self.model, "")
        finally:
            REGISTRY["heading"] = spec
        self.assertIn("[block failed: heading]", out)

    def test_missing_page_renders_none(self):
        self.assertIsNone(support.render_page(self.model, "ghost", ""))

    def test_raw_injection_surface_is_exactly_custom_html(self):
        """The only verbatim-injection point today is custom_html html/css.
        A markup probe planted in every *other* string field must come out
        escaped everywhere in the document."""
        model = json.loads(json.dumps(self.model))
        probe = "<QQPROBEQQ>"
        model["pages"][0]["blocks"][0]["props"]["text"] = probe  # heading text
        model["meta"]["name"] = probe                     # site name
        model["header"]["title"] = probe                  # header title
        model["pages"][0]["title"] = probe                # page title
        model["footer"]["text"] = probe                   # footer text
        html = support.render_page(model, "home", "")
        self.assertNotIn(probe, html,
                         msg="a text field injected raw markup — escaping regressed")
        self.assertGreaterEqual(html.count("&lt;QQPROBEQQ&gt;"), 4)
        # custom_html html/css remain the documented raw surface
        self.assertIn('<div class="probe-box">raw</div>', html)
        self.assertIn(".probe-box{color:red}", html)