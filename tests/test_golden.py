"""Golden files: the exact rendered bytes of every fixture, per page + CSS.

The diff IS the review: any intentional renderer change is regenerated with
`python3 -m tests --update-golden` and shows up as a one-line git diff.
"""

from tests import support


class GoldenTests(support.Sandbox):

    def _check_fixture(self, name):
        self.install(name)  # renderers consult ASSETS_DIR (asset_on_disk)
        model = support.fixture_model(name)
        stem = name.rsplit(".", 1)[0]
        for page in model["pages"]:
            key = page["key"]
            support.check_golden(self, "%s/%s.html" % (stem, key),
                                 support.render_page(model, key, "").encode("utf-8"))
        support.check_golden(self, stem + ".css",
                             support.gen_css(model).encode("utf-8"))

    def test_demo_golden(self):
        self._check_fixture("demo.json")

    def test_kitchen_sink_golden(self):
        self._check_fixture("kitchen-sink.json")