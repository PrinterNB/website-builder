"""Phase 4 custom code + analytics: meta.custom_code {head, body_end,
analytics_id}. head/body_end are the THIRD documented raw-injection surface
(alongside custom_html and the editor runtime) -- verbatim in preview AND
export. analytics_id is whitelisted to [A-Za-z0-9_-] before it reaches the
GoatCounter snippet."""

from tests import support


def _model(custom_code=None, site=None):
    m = {"meta": {"name": "Cc Site", "language": "en"},
         "theme": {}, "header": None, "footer": None,
         "pages": [{"key": "home", "title": "Home", "blocks": []}],
         "assets": {}}
    if custom_code is not None:
        m["meta"]["custom_code"] = custom_code
    if site is not None:
        m["site"] = site
    return m


class CustomCodeTests(support.Sandbox):

    def test_head_and_body_end_verbatim_in_export(self):
        m = _model({"head": '<link rel="me" href="https://x.example">\n<meta name="p" content="1">',
                    "body_end": "<script>console.log('tail')</script>"})
        doc = support.render_page(m, "home", "")
        self.assertIn('<link rel="me" href="https://x.example">', doc)
        self.assertIn('<meta name="p" content="1">', doc)
        self.assertIn("<script>console.log('tail')</script>", doc)
        # body_end lands before </body>, head inside <head>
        self.assertLess(doc.index('<link rel="me"'), doc.index("</head>"))
        self.assertLess(doc.index("console.log('tail')"), doc.index("</body>"))

    def test_head_and_body_end_verbatim_in_preview(self):
        m = _model({"head": "<style>.x{color:red}</style>", "body_end": "<!-- end -->"})
        doc = support.render_page(m, "home", "/preview/")
        self.assertIn("<style>.x{color:red}</style>", doc)
        self.assertIn("<!-- end -->", doc)

    def test_preview_and_export_agree_on_custom_code(self):
        """Parity: the custom-code bytes are identical in both bases (only the
        URL-bearing parts differ)."""
        cc = {"head": "<meta name='x' content='y'>", "body_end": "<script>t()</script>"}
        m = _model(cc, site={"url": "https://x.example", "url_style": "files"})
        export_doc = support.render_page(m, "home", "")
        preview_doc = support.render_page(m, "home", "/preview/")
        self.assertIn(cc["head"], export_doc)
        self.assertIn(cc["head"], preview_doc)
        self.assertIn(cc["body_end"], export_doc)
        self.assertIn(cc["body_end"], preview_doc)

    def test_empty_custom_code_changes_nothing(self):
        plain = _model()
        empty = _model({"head": "", "body_end": "", "analytics_id": ""})
        whitespace = _model({"head": "   ", "body_end": "\n", "analytics_id": "  "})
        for base in ("", "/preview/"):
            ref = support.render_page(plain, "home", base)
            self.assertEqual(support.render_page(empty, "home", base), ref)
            self.assertEqual(support.render_page(whitespace, "home", base), ref)

    def test_missing_custom_code_key_is_lenient(self):
        m = _model()
        m["meta"]["custom_code"] = None
        doc = support.render_page(m, "home", "")
        self.assertNotIn("goatcounter", doc)
        # wrong shape entirely
        m["meta"]["custom_code"] = "not-a-dict"
        doc = support.render_page(m, "home", "")
        self.assertNotIn("goatcounter", doc)

    def test_export_bytes_carry_custom_code(self):
        cc = {"head": "<meta name='probe' content='head'>",
              "body_end": "<script>/*probe-body*/</script>"}
        m = _model(cc)
        self.install("demo.json")
        model = support.load_model()
        model["meta"]["custom_code"] = cc
        res = support.do_export(model)
        self.assertTrue(res["ok"])
        home = (support.paths_mod.EXPORT_DIR / "index.html").read_bytes()
        self.assertIn(b"<meta name='probe' content='head'>", home)
        self.assertIn(b"<script>/*probe-body*/</script>", home)


class AnalyticsTests(support.Sandbox):

    SNIPPET = ('<script data-goatcounter="https://my-site.goatcounter.com/count" '
               'async src="//gc.zgo.at/count.js"></script>')

    def test_analytics_id_emitted(self):
        m = _model({"analytics_id": "my-site"})
        for base in ("", "/preview/"):
            doc = support.render_page(m, "home", base)
            self.assertIn(self.SNIPPET, doc)
            self.assertLess(doc.index("goatcounter"), doc.index("</body>"))

    def test_analytics_id_is_sanitized(self):
        # anything outside [A-Za-z0-9_-] suppresses the snippet entirely
        for bad in ('x" onerror="alert(1)', "a/b", "a b", "<script>", "a.b",
                    "a'b", 'a"b', "a\nb", "", "   "):
            m = _model({"analytics_id": bad})
            doc = support.render_page(m, "home", "")
            self.assertNotIn("goatcounter", doc,
                             msg="analytics_id %r leaked into the snippet" % bad)
            self.assertNotIn("onerror", doc)

    def test_analytics_with_custom_code_together(self):
        m = _model({"head": "<meta name=h>", "analytics_id": "abc_123-X"})
        doc = support.render_page(m, "home", "")
        self.assertIn("<meta name=h>", doc)
        self.assertIn('data-goatcounter="https://abc_123-X.goatcounter.com/count"', doc)

    def test_no_analytics_by_default(self):
        doc = support.render_page(_model(), "home", "")
        self.assertNotIn("goatcounter", doc)
        self.assertNotIn("gc.zgo.at", doc)