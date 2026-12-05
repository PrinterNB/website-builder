"""The keystone: preview bytes == renderer bytes == export bytes.

Every fixture page is fetched from a REAL running server with ?base=export and
compared against render_page(model, key, "") -- and against the on-disk export
written by do_export. The &edit=1 in the URL future-proofs the Phase 2 overlay:
even when the client asks for edit mode, base=export must strip it.
"""

import json

from tests import support


class ParityTests(support.ServerCase):

    def _check_fixture(self, name):
        self.install(name)
        model = support.fixture_model(name)

        for page in model["pages"]:
            key = page["key"]
            status, body = self.get("/preview/%s.html?base=export&edit=1" % key)
            self.assertEqual(status, 200, "%s/%s: preview did not answer 200" % (name, key))
            self.assertEqual(
                body, support.render_page(model, key, "").encode("utf-8"),
                msg="%s/%s: preview?base=export drifted from the renderer" % (name, key))

        # /preview/index.html is aliased to the home page (export names it index.html)
        if any(p.get("key") == "home" for p in model["pages"]):
            status, body = self.get("/preview/index.html?base=export")
            self.assertEqual(status, 200)
            self.assertEqual(body, support.render_page(model, "home", "").encode("utf-8"),
                             msg="%s: /preview/index.html alias drifted" % name)

        status, css = self.get("/preview/style.css")
        self.assertEqual(status, 200)
        self.assertEqual(css, support.gen_css(model).encode("utf-8"),
                         msg="%s: /preview/style.css drifted from gen_css" % name)

    def test_demo_parity(self):
        self._check_fixture("demo.json")

    def test_kitchen_sink_parity(self):
        self._check_fixture("kitchen-sink.json")

    def test_exported_files_match_the_renderer(self):
        """do_export's on-disk bytes must equal render_page(...) for every page."""
        self.install("demo.json")
        model = support.load_model()
        support.do_export(model)
        export_dir = support.paths_mod.EXPORT_DIR
        for page in model["pages"]:
            key = page["key"]
            fname = "index.html" if key == "home" else key + ".html"
            on_disk = (export_dir / fname).read_bytes()
            self.assertEqual(on_disk, support.render_page(model, key, "").encode("utf-8"),
                             msg="%s: export/%s drifted from the renderer" % (key, fname))
        self.assertEqual((export_dir / "style.css").read_bytes(),
                         support.gen_css(model).encode("utf-8"))

    def test_exported_bytes_contain_no_editor_artifacts(self):
        """Nothing editor-only may ever reach the export (Phase 2+ guard)."""
        for name in support.FIXTURES:
            self.install(name)
            model = support.load_model()
            res = support.do_export(model)
            for fname in res["files"]:
                blob = (support.paths_mod.EXPORT_DIR / fname).read_bytes()
                for artifact in support.EDITOR_ARTIFACTS:
                    self.assertNotIn(artifact, blob,
                                     msg="%s/%s leaks editor artifact %r"
                                         % (name, fname, artifact))

    def test_unknown_page_is_404(self):
        self.install("demo.json")
        status, _ = self.get("/preview/no-such-page.html?base=export")
        self.assertEqual(status, 404)