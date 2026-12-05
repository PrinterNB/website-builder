"""Phase 4 SEO: site.url, slugs, dir-style URLs, sitemap, robots, 404,
canonical, JSON-LD, per-page seo overrides.

Parity rule under test: a model WITHOUT site.url must render/export
byte-identically to the pre-SEO behavior (goldens + parity tests prove the
renderer half; this file proves the export-map half).
"""

import json

from tests import support

from wxb.export.seo import not_found_html, robots_txt, seo_files, site_url, sitemap_xml
from wxb.text import anchored_href, export_name, page_href


def _model(site=None, slugs=None):
    """A tiny two-page model; slugs maps page key -> slug."""
    pages = []
    for key, title in (("home", "Home"), ("about", "About")):
        p = {"key": key, "title": title, "blocks": []}
        if slugs and key in slugs:
            p["slug"] = slugs[key]
        pages.append(p)
    m = {"meta": {"name": "Seo Site", "language": "en"}, "theme": {},
         "header": None, "footer": None, "pages": pages, "assets": {}}
    if site is not None:
        m["site"] = site
    return m


class SiteUrlTests(support.Sandbox):

    def test_lenient_read(self):
        # missing site, wrong types, empty url -- all degrade to ""
        self.assertEqual(site_url({}), "")
        self.assertEqual(site_url({"site": None}), "")
        self.assertEqual(site_url({"site": "not-a-dict"}), "")
        self.assertEqual(site_url({"site": {"url": ""}}), "")
        self.assertEqual(site_url({"site": {"url": "ftp://x.example"}}), "")
        self.assertEqual(site_url({"site": {"url": "example.com"}}), "")
        self.assertEqual(site_url({"site": {"url": "https://x.example"}}),
                         "https://x.example")
        # trailing slash stripped
        self.assertEqual(site_url({"site": {"url": "https://x.example/"}}),
                         "https://x.example")

    def test_export_name_files_and_dirs(self):
        files = _model(site={"url": "https://x.example", "url_style": "files"})
        self.assertEqual(export_name(files, "home"), "index.html")
        self.assertEqual(export_name(files, "about"), "about.html")
        dirs = _model(site={"url": "https://x.example", "url_style": "dirs"},
                       slugs={"about": "meet-me"})
        self.assertEqual(export_name(dirs, "home"), "index.html")
        self.assertEqual(export_name(dirs, "about"), "meet-me/index.html")
        # no slug -> key
        self.assertEqual(export_name(dirs, "home"), "index.html")
        # default style is files
        self.assertEqual(export_name(_model(), "about"), "about.html")

    def test_page_href_dirs(self):
        dirs = _model(site={"url": "https://x.example", "url_style": "dirs"},
                      slugs={"about": "meet-me"})
        self.assertEqual(page_href("home", "", dirs), "index.html")
        self.assertEqual(page_href("about", "", dirs), "meet-me/index.html")
        # preview base is unchanged by dirs style
        self.assertEqual(page_href("about", "/preview/", dirs), "/preview/about.html")
        # no model -> legacy behavior
        self.assertEqual(page_href("about", ""), "about.html")
        self.assertEqual(page_href("home", ""), "index.html")

    def test_anchored_href_dirs(self):
        dirs = _model(site={"url": "https://x.example", "url_style": "dirs"},
                      slugs={"about": "meet-me"})
        self.assertEqual(anchored_href("about", "", "pricing", dirs),
                         "meet-me/index.html#pricing")
        self.assertTrue(anchored_href("about", "/preview/", "pricing", dirs)
                        .startswith("/preview/about.html?v="))


class SeoFilesTests(support.Sandbox):

    def test_no_site_url_still_emits_robots_and_404(self):
        m = _model()
        names = [n for n, _ in seo_files(m)]
        self.assertEqual(names, ["robots.txt", "404.html"])
        robots = dict(seo_files(m))["robots.txt"].decode()
        self.assertIn("User-agent: *", robots)
        self.assertIn("Allow: /", robots)
        self.assertNotIn("Sitemap", robots)

    def test_site_url_adds_sitemap_line_and_xml(self):
        m = _model(site={"url": "https://x.example", "url_style": "files"})
        names = [n for n, _ in seo_files(m)]
        self.assertEqual(names, ["robots.txt", "sitemap.xml", "404.html"])
        robots = dict(seo_files(m))["robots.txt"].decode()
        self.assertIn("Sitemap: https://x.example/sitemap.xml", robots)
        xml = dict(seo_files(m))["sitemap.xml"].decode()
        self.assertIn("<loc>https://x.example/</loc>", xml)
        self.assertIn("<loc>https://x.example/about.html</loc>", xml)
        # deterministic: page order
        self.assertLess(xml.index("https://x.example/"), xml.index("about.html"))

    def test_sitemap_dirs_absolute_and_escaped(self):
        m = _model(site={"url": "https://x.example", "url_style": "dirs"},
                   slugs={"about": "meet-me"})
        xml = sitemap_xml(m).decode()
        self.assertIn("<loc>https://x.example/meet-me</loc>", xml)
        # never half-absolute
        self.assertNotIn("<loc>/", xml)
        self.assertNotIn("<loc>about", xml)

    def test_sitemap_skips_item_template_pages(self):
        # regression: build_export_map skips template pages but the sitemap
        # advertised them -- a <loc> for a document that is never written
        from tests.test_collections import _blog
        m = _blog(site={"url": "https://x.example", "url_style": "files"})
        xml = sitemap_xml(m).decode()
        self.assertNotIn("/post", xml)          # the template page key
        self.assertIn("<loc>https://x.example/</loc>", xml)

    def test_sitemap_none_without_url(self):
        self.assertIsNone(sitemap_xml(_model()))
        self.assertIsNone(sitemap_xml(_model(site={"url": "ftp://x"})))

    def test_404_links_home_in_both_modes(self):
        for style in ("files", "dirs"):
            m = _model(site={"url": "https://x.example", "url_style": style})
            html = not_found_html(m).decode()
            self.assertIn('href="index.html"', html)
            self.assertIn("noindex", html)
        # dirs mode: 404.html still links to the root index.html
        m = _model(site={"url": "https://x.example", "url_style": "dirs"},
                   slugs={"about": "meet-me"})
        self.assertIn('href="index.html"', not_found_html(m).decode())


class ExportMapSeoTests(support.Sandbox):

    def test_dirs_mode_export_names_and_links(self):
        self.install("demo.json")
        model = support.load_model()
        model["site"] = {"url": "https://example.com", "url_style": "dirs"}
        model["pages"][1]["slug"] = "meet-me"  # about -> meet-me/index.html
        names = [n for n, _ in support.build_export_map(model)]
        self.assertIn("index.html", names)
        self.assertIn("meet-me/index.html", names)
        self.assertNotIn("about.html", names)
        self.assertIn("sitemap.xml", names)
        self.assertIn("robots.txt", names)
        self.assertIn("404.html", names)
        # internal links inside the about page point at the dirs path
        about = dict(support.build_export_map(model))["meet-me/index.html"].decode()
        self.assertIn('href="index.html"', about)  # header "Home" button
        self.assertNotIn('href="about.html"', about)

    def test_files_mode_map_unchanged_plus_seo(self):
        self.install("demo.json")
        model = support.load_model()
        names = [n for n, _ in support.build_export_map(model)]
        # pages + css + the demo fixture's referenced assets + SEO files.
        # (An earlier version of this test asserted NO assets here -- that had
        # silently baked in the referenced_assets props bug: v2 nodes keep
        # fields in props, so image/gallery references were being dropped.)
        self.assertEqual(names[:3], ["index.html", "about.html", "style.css"])
        self.assertEqual(names[3:6], ["assets/demo-photo.png",
                                      "assets/demo-portrait.png",
                                      "assets/demo-square.png"])
        self.assertEqual(names[6:], ["robots.txt", "404.html"])

    def test_no_site_url_zero_seo_page_output(self):
        """Parity rule: no site.url -> pages carry no canonical/sitemap/JSON-LD
        and the export map has no sitemap.xml."""
        self.install("demo.json")
        model = support.load_model()
        for page in model["pages"]:
            doc = support.render_page(model, page["key"], "")
            self.assertNotIn("canonical", doc)
            self.assertNotIn("ld+json", doc)
            self.assertNotIn('name="robots"', doc)
        names = [n for n, _ in support.build_export_map(model)]
        self.assertNotIn("sitemap.xml", names)
        self.assertIn("robots.txt", names)
        self.assertIn("404.html", names)


class CanonicalSeoTests(support.Sandbox):

    def test_canonical_and_jsonld_on_export_base(self):
        self.install("demo.json")
        model = support.load_model()
        model["site"] = {"url": "https://example.com", "url_style": "files"}
        home = support.render_page(model, "home", "")
        self.assertIn('<link rel="canonical" href="https://example.com/">', home)
        self.assertIn('type="application/ld+json"', home)
        self.assertIn('"@type": "WebSite"', home)
        about = support.render_page(model, "about", "")
        self.assertIn('<link rel="canonical" href="https://example.com/about.html">', about)
        self.assertNotIn("ld+json", about)  # WebSite block is home-only

    def test_canonical_dirs_strips_index(self):
        self.install("demo.json")
        model = support.load_model()
        model["site"] = {"url": "https://example.com", "url_style": "dirs"}
        model["pages"][1]["slug"] = "meet-me"
        about = support.render_page(model, "about", "")
        self.assertIn('<link rel="canonical" href="https://example.com/meet-me">', about)

    def test_preview_base_never_gets_seo_tags(self):
        self.install("demo.json")
        model = support.load_model()
        model["site"] = {"url": "https://example.com", "url_style": "files"}
        doc = support.render_page(model, "home", "/preview/")
        self.assertNotIn("canonical", doc)
        self.assertNotIn("ld+json", doc)

    def test_page_seo_overrides(self):
        self.install("demo.json")
        model = support.load_model()
        model["site"] = {"url": "https://example.com", "url_style": "files"}
        model["pages"][1]["seo"] = {"title": "Custom Title",
                                    "description": "A & <b>desc</b>",
                                    "noindex": True}
        about = support.render_page(model, "about", "")
        self.assertIn("<title>Custom Title</title>", about)
        self.assertIn('<meta name="description" content="A &amp; &lt;b&gt;desc&lt;/b&gt;">', about)
        self.assertIn('<meta name="robots" content="noindex">', about)
        # noindex False/absent -> no robots meta
        model["pages"][0]["seo"] = {"noindex": False}
        home = support.render_page(model, "home", "")
        self.assertNotIn('name="robots"', home)

    def test_seo_title_without_url(self):
        """seo.title overrides <title> even without site.url (the title is not
        a URL, so the parity rule does not bind it)."""
        self.install("demo.json")
        model = support.load_model()
        model["pages"][1]["seo"] = {"title": "Only Title"}
        about = support.render_page(model, "about", "")
        self.assertIn("<title>Only Title</title>", about)
        self.assertNotIn("canonical", about)


class SeoServerTests(support.ServerCase):

    def test_export_serves_seo_files(self):
        self.install("demo.json")
        status, body = self.post("/api/export")
        self.assertEqual(status, 200)
        files = json.loads(body)["files"]
        self.assertIn("robots.txt", files)
        self.assertIn("404.html", files)
        self.assertNotIn("sitemap.xml", files)  # demo fixture has no site.url
        status, robots = self.get("/export/robots.txt")
        self.assertEqual(status, 200)
        self.assertIn(b"User-agent: *", robots)
        status, nf = self.get("/export/404.html")
        self.assertEqual(status, 200)
        self.assertIn(b"Page not found", nf)