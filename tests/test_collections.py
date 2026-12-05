"""Phase 5: collections / the blog. The exporter fan-out, draft filtering,
`ref` substitution (and its escaping), and the two collection blocks.

The parity rule under test here is the negative one: a model with NO
collections must export exactly what it exported before Phase 5 -- the golden
and parity suites prove that for the fixtures; this file proves the fan-out is
additive by checking a collection-free model produces no collection files."""

import json
import xml.etree.ElementTree as ET

from tests import support

from wxb import collections as C
from wxb.export import build_export_map, do_export
from wxb.registry.defaults import default_block
from wxb.registry.schema import build_schema
from wxb.registry.validate import validate_model


def _blog(site=None, tags=True):
    """A two-page model: home + an item template, one collection, three items
    (one of them a draft)."""
    fields = [{"key": "title", "kind": "text", "required": True},
              {"key": "body", "kind": "richtext"},
              {"key": "slug", "kind": "text"},
              {"key": "date", "kind": "date"},
              {"key": "draft", "kind": "bool"}]
    if tags:
        fields.append({"key": "tags", "kind": "strings"})
    items = [
        {"id": "i_1", "fields": {"title": "Hello", "slug": "hello", "body": "First post.",
                                 "date": "2026-01-15", "draft": False,
                                 "tags": ["news", "intro"]}},
        {"id": "i_2", "fields": {"title": "Second", "slug": "second",
                                 "body": "Second post.", "date": "2026-03-02",
                                 "draft": False, "tags": ["intro"]}},
        {"id": "i_3", "fields": {"title": "Unpublished", "slug": "unpublished",
                                 "body": "A draft.", "date": "2026-04-04",
                                 "draft": True, "tags": ["news"]}},
    ]
    model = {
        "version": 2,
        "meta": {"name": "Blog", "language": "en"},
        "theme": {"accent": "#2b59c6", "background": "#f7f6f3", "text": "#1d2430",
                  "font": "sans", "content_width": 720},
        "header": {"title": "Blog", "buttons": [{"label": "Home", "to": "home"}]},
        "pages": [
            {"id": "p_home", "key": "home", "title": "Home", "blocks": []},
            {"id": "p_post", "key": "post", "title": "Post", "collection": "posts",
             "template": True,
             "blocks": [{"id": "b_title", "type": "heading",
                         "props": {"text": {"ref": "title"}, "level": 1}},
                        {"id": "b_body", "type": "paragraph",
                         "props": {"text": {"ref": "body"}}}]},
        ],
        "collections": [{"key": "posts", "label": "Posts", "singular": "Post",
                         "slug_field": "slug", "date_field": "date",
                         "draft_field": "draft", "fields": fields}],
        "items": {"posts": items},
        "assets": {},
    }
    if site is not None:
        model["site"] = site
    return model


class CollectionModelTests(support.Sandbox):

    def test_lenient_reads(self):
        model = _blog()
        self.assertEqual([c["key"] for c in C.collections_of(model)], ["posts"])
        self.assertEqual(C.get_collection(model, "posts")["label"], "Posts")
        self.assertIsNone(C.get_collection(model, "nope"))
        self.assertEqual(C.get_collection({}, "posts"), None)
        self.assertEqual(C.collections_of({"collections": "nope"}), [])
        self.assertEqual(C.collections_of({"collections": [None, 3, {"key": "OK"}]}), [])
        # a duplicate key collapses to one collection
        dup = {"collections": [{"key": "p", "label": "a"}, {"key": "p", "label": "b"}]}
        self.assertEqual(len(C.collections_of(dup)), 1)

    def test_items_lenient(self):
        model = _blog()
        self.assertEqual(len(C.items_of(model, "posts")), 3)
        self.assertEqual(C.items_of(model, "nope"), [])
        self.assertEqual(C.items_of({"items": "nope"}, "posts"), [])
        # an item with no id / no fields still comes back usable
        odd = {"items": {"c": [{"fields": {"title": "x"}}, "nope", None]}}
        got = C.items_of(odd, "c")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["id"], "i_1")
        self.assertEqual(got[0]["fields"], {"title": "x"})

    def test_draft_filtering(self):
        model = _blog()
        published = C.published_items(model, "posts")
        self.assertEqual([it["id"] for it in published], ["i_1", "i_2"])
        self.assertTrue(C.is_draft(C.get_collection(model, "posts"),
                                   C.items_of(model, "posts")[2]))
        # truthy strings count as drafts, "false" does not
        coll = C.get_collection(model, "posts")
        for value, expected in ((True, True), ("yes", True), ("false", False),
                                ("", False), (None, False), (False, False)):
            self.assertEqual(C.is_draft(coll, {"fields": {"draft": value}}), expected,
                             msg="draft=%r" % value)

    def test_slug_and_title_conventions(self):
        model = _blog()
        coll = C.get_collection(model, "posts")
        item = C.items_of(model, "posts")[0]
        self.assertEqual(C.item_slug(model, "posts", item), "hello")
        self.assertEqual(C.item_title(model, "posts", item), "Hello")
        # no slug field -> fall back to the title -> then to the id
        bare = C.get_collection({"collections": [{"key": "c", "fields": [
            {"key": "title", "kind": "text"}]}], "items": {"c": [
                {"id": "x_1", "fields": {"title": "My Post!"}}]}}, "c")
        self.assertEqual(C.item_slug(bare, "c", {"id": "x_1",
                                                 "fields": {"title": "My Post!"}}),
                         "my-post")
        # anything outside [a-z0-9] is a separator -- including accents, which
        # is deliberate: a slug must be safe in a URL on every host
        self.assertEqual(C.slugify("  Hello, World!  "), "hello-world")
        self.assertEqual(C.slugify("Héllo"), "h-llo")
        self.assertEqual(C.slugify(""), "")

    def test_sort_is_deterministic(self):
        model = _blog()
        items = C.published_items(model, "posts")
        by_date = C.sort_items(model, "posts", items, "date")
        self.assertEqual([it["id"] for it in by_date], ["i_2", "i_1"])  # newest first
        self.assertEqual(C.sort_items(model, "posts", list(reversed(items)), "date"),
                         by_date, "sort must not depend on input order")
        by_title = C.sort_items(model, "posts", items, "title")
        self.assertEqual([it["id"] for it in by_title], ["i_1", "i_2"])
        # undated items sort last, together
        undated = [{"id": "a", "fields": {"title": "A", "date": ""}},
                   {"id": "b", "fields": {"title": "B", "date": "2020-01-01"}}]
        self.assertEqual([it["id"] for it in C.sort_items(model, "posts", undated, "date")],
                         ["b", "a"])

    def test_date_formatting(self):
        self.assertEqual(C.format_date("2026-03-14", "iso"), "2026-03-14")
        self.assertEqual(C.format_date("2026-03-14T10:00:00", "iso"), "2026-03-14")
        self.assertEqual(C.format_date("2026-03-14", "long"), "14 March 2026")
        self.assertEqual(C.format_date("2026-03-14", "medium"), "Mar 14, 2026")
        self.assertEqual(C.format_date("2026-03-14", "off"), "")
        self.assertEqual(C.format_date("", "medium"), "")
        # an unparseable date is shown as written, never guessed at
        self.assertEqual(C.format_date("sometime next spring", "medium"),
                         "sometime next spring")

    def test_relative_href(self):
        self.assertEqual(C.relative_href("", "posts/hello/index.html"),
                         "posts/hello/index.html")
        self.assertEqual(C.relative_href("posts", "posts/hello/index.html"),
                         "hello/index.html")
        self.assertEqual(C.relative_href("posts/hello", "posts/second/index.html"),
                         "../second/index.html")
        self.assertEqual(C.relative_href("posts/tag/news", "posts/hello/index.html"),
                         "../../hello/index.html")

    def test_template_page_lookup(self):
        model = _blog()
        self.assertEqual(C.template_page(model, "posts")["key"], "post")
        self.assertIsNone(C.template_page(model, "nope"))
        self.assertTrue(C.is_template_page({"template": True}))
        self.assertFalse(C.is_template_page({"template": False}))
        self.assertFalse(C.is_template_page("nope"))


class RefTests(support.Sandbox):

    def test_prop_level_ref(self):
        from wxb.render.refs import resolve_refs
        node = {"id": "b", "type": "paragraph", "props": {"text": {"ref": "body"}}}
        out = resolve_refs(node, {"id": "i", "fields": {"body": "Hi **there**"}})
        self.assertEqual(out["props"]["text"], "Hi **there**")
        # the caller's node is never mutated (the store caches the model)
        self.assertEqual(node["props"]["text"], {"ref": "body"})

    def test_node_level_ref(self):
        from wxb.render.refs import resolve_refs
        node = {"id": "b", "type": "paragraph", "props": {}, "ref": {"field": "body"}}
        out = resolve_refs(node, {"fields": {"body": "bound"}})
        self.assertEqual(out["props"]["text"], "bound")
        custom = {"id": "c", "type": "custom_html", "props": {},
                  "ref": {"field": "html"}}
        self.assertEqual(resolve_refs(custom, {"fields": {"html": "<b>x</b>"}})
                         ["props"]["html"], "<b>x</b>")

    def test_unresolvable_ref_is_empty_not_a_chip(self):
        from wxb.render.refs import resolve_refs
        node = {"id": "b", "type": "paragraph", "props": {"text": {"ref": "ghost"}}}
        self.assertEqual(resolve_refs(node, {"fields": {}})["props"]["text"], "")

    def test_unbound_node_is_returned_unchanged(self):
        from wxb.render.refs import has_refs, resolve_refs
        node = {"id": "b", "type": "paragraph", "props": {"text": "plain"}}
        self.assertIs(resolve_refs(node, {"fields": {}}), node)
        self.assertFalse(has_refs(node))
        self.assertTrue(has_refs({"props": {"text": {"ref": "x"}}}))

    def test_value_coercion(self):
        self.assertEqual(C.coerce(None), "")
        self.assertEqual(C.coerce(True), "true")
        self.assertEqual(C.coerce(["a", "b"]), "a, b")
        self.assertEqual(C.coerce({"a": 1}), "")
        self.assertEqual(C.coerce(7), "7")


class ExportFanOutTests(support.Sandbox):

    def setUp(self):
        super().setUp()
        support.save_model(_blog(site={"url": "https://blog.example"}))
        self.model = support.load_model()
        self.files = dict(build_export_map(self.model))

    def test_item_pages_one_per_published_item(self):
        self.assertIn("posts/hello/index.html", self.files)
        self.assertIn("posts/second/index.html", self.files)
        self.assertNotIn("post.html", self.files,
                         "the item template must not be exported as itself")

    def test_drafts_are_never_exported(self):
        self.assertNotIn("posts/unpublished/index.html", self.files)
        blob = b"".join(self.files.values())
        self.assertNotIn(b"Unpublished", blob)
        self.assertNotIn(b"A draft.", blob)

    def test_listing_and_tag_pages(self):
        self.assertIn("posts/index.html", self.files)
        self.assertIn("posts/tag/news/index.html", self.files)
        self.assertIn("posts/tag/intro/index.html", self.files)
        # the news tag page must not list the draft
        news = self.files["posts/tag/news/index.html"].decode()
        self.assertNotIn("Unpublished", news)

    def test_feed_only_with_a_site_url(self):
        self.assertIn("posts/feed.xml", self.files)
        plain = dict(build_export_map(_blog()))
        self.assertNotIn("posts/feed.xml", plain)

    def test_feed_is_well_formed_rss(self):
        root = ET.fromstring(self.files["posts/feed.xml"])
        self.assertEqual(root.tag, "rss")
        self.assertEqual(root.get("version"), "2.0")
        channel = root.find("channel")
        self.assertTrue(channel.find("title").text)
        items = channel.findall("item")
        self.assertEqual(len(items), 2)          # the draft is not in the feed
        # newest first
        self.assertEqual(items[0].find("title").text, "Second")
        for it in items:
            self.assertTrue(it.find("link").text.startswith("https://blog.example/"))
            self.assertTrue(it.find("guid").text)

    def test_feed_is_escaped(self):
        model = _blog()
        model["site"] = {"url": "https://blog.example"}
        model["items"]["posts"][0]["fields"]["title"] = 'Rss & <feed> "test"'
        model["items"]["posts"][0]["fields"]["body"] = "<script>alert(1)</script>"
        feed = dict(build_export_map(model))["posts/feed.xml"]
        root = ET.fromstring(feed)              # parses => well-formed
        titles = [it.find("title").text for it in root.findall("channel/item")]
        self.assertIn('Rss & <feed> "test"', titles)
        # and the body's markup is stripped, not carried through
        self.assertNotIn(b"<script>", feed)
        descs = [it.find("description").text for it in root.findall("channel/item")]
        self.assertNotIn("<script>", descs)

    def test_search_json_shape(self):
        entries = json.loads(self.files["search.json"])
        self.assertIsInstance(entries, list)
        self.assertEqual(len(entries), 2)
        for e in entries:
            self.assertEqual(sorted(e), ["date", "text", "title", "url"])
            self.assertTrue(e["title"] and e["url"] and e["text"])
        self.assertEqual([e["url"] for e in entries],
                         sorted(e["url"] for e in entries), "sorted by url")
        self.assertEqual(entries[0]["url"], "posts/hello/index.html")

    def test_search_json_is_absent_without_collections(self):
        self.assertNotIn("search.json", dict(build_export_map(_blog(tags=True) | {
            "collections": [], "items": {}})))

    def test_search_js_ships_next_to_search_json(self):
        """The vanilla search widget is emitted only with the collections
        fan-out -- a collection-free site gains no new files."""
        self.assertIn("search.js", self.files)
        js = self.files["search.js"].decode()
        # JS-ish: a comment header, no build artifacts, no imports
        self.assertTrue(js.startswith("/*"), "must start with a comment")
        self.assertIn("wxbSearch", js)
        self.assertIn("data-wxb-search", js)
        self.assertNotIn("import ", js)
        plain = dict(build_export_map(_blog() | {"collections": [], "items": {}}))
        self.assertNotIn("search.js", plain)

    def test_search_js_is_deterministic(self):
        self.assertEqual(self.files["search.js"],
                         dict(build_export_map(support.load_model()))["search.js"])

    def test_item_page_links_are_relative_to_its_depth(self):
        page = self.files["posts/hello/index.html"].decode()
        self.assertIn('href="../../style.css"', page)
        self.assertIn('href="../../index.html"', page)   # home is index.html
        self.assertIn("<title>Hello — Blog</title>", page)

    def test_listing_links_point_at_item_pages(self):
        listing = self.files["posts/index.html"].decode()
        self.assertIn('href="hello/index.html"', listing)
        self.assertIn('href="second/index.html"', listing)
        home = self.files["index.html"].decode()
        self.assertNotIn("wb-coll", home, "home has no collection block here")

    def test_refs_are_escaped_in_export(self):
        model = _blog()
        model["items"]["posts"][0]["fields"]["title"] = "<script>alert(1)</script>"
        model["items"]["posts"][0]["fields"]["body"] = "<img src=x onerror=alert(1)>"
        page = dict(build_export_map(model))["posts/hello/index.html"].decode()
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertNotIn("<img src=x", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("&lt;img src=x", page)

    def test_do_export_writes_the_fan_out(self):
        res = do_export(self.model)
        self.assertTrue(res["ok"])
        for name in ("posts/hello/index.html", "posts/index.html",
                     "posts/tag/news/index.html", "posts/feed.xml",
                     "search.json", "search.js"):
            self.assertTrue((support.paths_mod.EXPORT_DIR / name).is_file(), name)
        self.assertFalse((support.paths_mod.EXPORT_DIR / "post.html").exists())

    def test_collection_free_model_is_unchanged(self):
        model = _blog()
        model["collections"] = []
        model["items"] = {}
        names = [n for n, _ in build_export_map(model)]
        self.assertEqual([n for n in names if n.startswith("posts/")], [])
        self.assertNotIn("search.json", names)
        self.assertNotIn("post.html", names, "a template page with no collection")

    def test_duplicate_item_slugs_do_not_collide(self):
        """Two items sharing a slug must not overwrite each other in the export
        (and the zip must not carry two members of one name)."""
        model = _blog()
        model["items"]["posts"][1]["fields"]["slug"] = "hello"   # == item 1's slug
        names = [n for n, _ in build_export_map(model)]
        self.assertEqual(len(names), len(set(names)), "duplicate export names")
        self.assertIn("posts/hello/index.html", names)
        self.assertTrue([n for n in names if n.startswith("posts/hello-")], names)

    def test_collision_suffix_from_item_id_is_slugified(self):
        """Regression: the collision suffix interpolated the RAW item id into
        the export path; ids are only checked for being a non-empty string, so
        an id like "../../OUTSIDE" escaped the export directory."""
        model = _blog()
        model["items"]["posts"][1]["fields"]["slug"] = "hello"  # collides
        model["items"]["posts"][1]["id"] = "z/../../../OUTSIDE"
        names = [n for n, _ in build_export_map(model)]
        for name in names:
            self.assertNotIn("..", name.split("/"), name)
        self.assertTrue([n for n in names if n.startswith("posts/hello-")], names)

    def test_canonical_uses_doc_path_for_generated_docs(self):
        """The canonical must be the document's real export path -- not a
        synthetic key (_list_posts) and not a pre-collision slug."""
        from wxb.render.page import render_page
        model = _blog(site={"url": "https://x.example", "url_style": "files"})
        coll = C.get_collection(model, "posts")
        item = C.items_of(model, "posts")[0]
        html = render_page(model, "post", "../../", item=item, collection=coll,
                           doc_path="posts/hello/index.html")
        self.assertIn('<link rel="canonical" href="https://x.example/posts/hello">', html)
        self.assertNotIn("_list", html)

    def test_a_page_keyed_like_the_collection_wins(self):
        """dirs-style URLs put an authored page at <key>/index.html -- exactly
        where the generated listing wants to go. The author's page wins; the
        generated one is dropped rather than overwriting it."""
        model = _blog(site={"url": "https://blog.example", "url_style": "dirs"})
        model["pages"].append({"id": "p_posts", "key": "posts", "title": "Posts",
                               "blocks": []})
        names = [n for n, _ in build_export_map(model)]
        self.assertEqual(len(names), len(set(names)), "duplicate export names")
        self.assertIn("posts/index.html", names)

    def test_export_is_deterministic(self):
        again = dict(build_export_map(support.load_model()))
        self.assertEqual(sorted(again), sorted(self.files))
        for name in self.files:
            self.assertEqual(again[name], self.files[name], name)


class CollectionBlockTests(support.Sandbox):

    def test_collection_list_renders_published_items(self):
        model = _blog()
        out = _render_block({"id": "b", "type": "collection_list",
                             "props": {"collection": "posts"}}, model, "")
        self.assertIn("wb-coll-list", out)
        self.assertIn(">Hello<", out)
        self.assertIn(">Second<", out)
        self.assertNotIn("Unpublished", out)

    def test_collection_list_limit_and_layout(self):
        model = _blog()
        out = _render_block({"id": "b", "type": "collection_list",
                             "props": {"collection": "posts", "limit": 1,
                                       "layout": "grid"}}, model, "")
        self.assertIn("wb-coll-grid", out)
        self.assertEqual(out.count("wb-coll-item"), 1)

    def test_collection_list_sort_by_title(self):
        model = _blog()
        out = _render_block({"id": "b", "type": "collection_list",
                             "props": {"collection": "posts", "sort": "title"}},
                            model, "")
        self.assertLess(out.index(">Hello<"), out.index(">Second<"))

    def test_collection_list_unknown_collection_chips(self):
        out = _render_block({"id": "b", "type": "collection_list",
                             "props": {"collection": "ghost"}}, _blog(), "")
        self.assertIn("[unknown collection: ghost]", out)

    def test_collection_list_empty_chips(self):
        model = _blog()
        model["items"]["posts"] = [it for it in model["items"]["posts"]
                                   if it["fields"].get("draft")]
        out = _render_block({"id": "b", "type": "collection_list",
                             "props": {"collection": "posts"}}, model, "")
        self.assertIn("[no published items in posts]", out)

    def test_pagination_slices_are_static_pages(self):
        """A query string cannot page a folder of .html files, so the exporter
        writes one document per slice and the block links between them."""
        model = _blog()
        model["pages"][0]["blocks"] = [
            {"id": "b", "type": "collection_list",
             "props": {"collection": "posts", "limit": 1, "paginate": True}}]
        files = dict(build_export_map(model))
        self.assertIn("posts/index.html", files)
        self.assertIn("posts/page/2/index.html", files)
        first = files["posts/index.html"].decode()
        self.assertIn('rel="next"', first)
        self.assertNotIn('rel="prev"', first)
        second = files["posts/page/2/index.html"].decode()
        self.assertIn('rel="prev"', second)
        # posts/page/2/ -> posts/ is two levels up
        self.assertIn('href="../../index.html"', second)
        self.assertNotIn('rel="next"', second)
        # each slice shows exactly one item
        self.assertEqual(first.count('class="wb-coll-item"'), 1)
        self.assertEqual(second.count('class="wb-coll-item"'), 1)

    def test_pagination_off_means_one_page(self):
        model = _blog()
        model["pages"][0]["blocks"] = [
            {"id": "b", "type": "collection_list",
             "props": {"collection": "posts", "limit": 1, "paginate": False}}]
        names = [n for n, _ in build_export_map(model)]
        self.assertNotIn("posts/page/2/index.html", names)

    def test_collection_list_dates_and_tags(self):
        out = _render_block({"id": "b", "type": "collection_list",
                             "props": {"collection": "posts",
                                       "date_format": "long"}}, _blog(), "")
        self.assertIn('datetime="2026-03-02"', out)
        self.assertIn("2 March 2026", out)
        self.assertIn("wb-coll-tag", out)

    def test_collection_item_outside_a_template_chips(self):
        out = support.render_block({"id": "b", "type": "collection_item",
                                    "props": {"collection": "posts"}}, _blog(), "")
        self.assertIn("[collection_item outside an item template]", out)

    def test_collection_item_renders_the_item(self):
        from wxb.render.blocks import render_node
        from wxb.render.ctx import RenderCtx
        model = _blog()
        ctx = RenderCtx(model, "../../", False,
                        item=C.items_of(model, "posts")[0],
                        collection=C.get_collection(model, "posts"),
                        doc_path="posts/hello/index.html")
        out = render_node({"id": "b", "type": "collection_item",
                           "props": {"collection": "posts", "date_format": "iso"}}, ctx)
        self.assertIn("<article", out)
        self.assertIn(">Hello<", out)
        self.assertIn('datetime="2026-01-15"', out)
        self.assertIn("First post.", out)

    def test_template_page_renders_one_item(self):
        model = _blog()
        item = C.items_of(model, "posts")[1]
        doc = support.render_page(model, "post", "../../", item=item,
                                  collection=C.get_collection(model, "posts"))
        self.assertIn("<title>Second — Blog</title>", doc)
        self.assertIn("Second post.", doc)
        self.assertIn('href="../../style.css"', doc)
        self.assertNotIn("First post.", doc)


def _render_block(node, model, base="", item=None):
    """Render one block on a throwaway home page."""
    from wxb.render.ctx import RenderCtx
    from wxb.render.blocks import render_node
    model = json.loads(json.dumps(model))
    model["pages"] = [{"key": "home", "title": "Home", "blocks": [node]}]
    ctx = RenderCtx(model, base, False, item=item)
    return render_node(node, ctx)


class CollectionValidationTests(support.Sandbox):

    def test_valid_blog_validates(self):
        self.assertEqual(validate_model(_blog()), [])

    def test_unknown_collection_key_on_a_block(self):
        model = _blog()
        model["pages"][0]["blocks"] = [{"id": "b", "type": "collection_list",
                                        "props": {"collection": "ghost"}}]
        errs = validate_model(model)
        self.assertTrue(any("unknown collection" in e for e in errs), errs)

    def test_unknown_collection_key_on_a_page(self):
        model = _blog()
        model["pages"][1]["collection"] = "ghost"
        errs = validate_model(model)
        self.assertTrue(any("unknown collection" in e for e in errs), errs)

    def test_items_without_a_collection(self):
        model = _blog()
        model["items"]["ghost"] = []
        self.assertTrue(any("no matching collection" in e
                            for e in validate_model(model)))

    def test_bad_collection_shape(self):
        for bad in ("nope", [None], [{"key": "Bad Key"}], [{"key": "a"}, {"key": "a"}]):
            model = _blog()
            model["collections"] = bad
            self.assertTrue(validate_model(model), msg="collections=%r accepted" % bad)

    def test_role_field_must_be_declared(self):
        model = _blog()
        model["collections"][0]["date_field"] = "ghost"
        self.assertTrue(any("date_field" in e for e in validate_model(model)))

    def test_bad_field_kind_and_duplicate_key(self):
        model = _blog()
        model["collections"][0]["fields"].append({"key": "title", "kind": "text"})
        self.assertTrue(any("duplicate field key" in e for e in validate_model(model)))
        model = _blog()
        model["collections"][0]["fields"].append({"key": "x", "kind": "video"})
        self.assertTrue(any("kind must be one of" in e for e in validate_model(model)))

    def test_bad_item_shape(self):
        model = _blog()
        model["items"]["posts"] = [{"id": "i_1"}, {"id": "i_1"}]
        errs = validate_model(model)
        self.assertTrue(any("duplicate item id" in e for e in errs), errs)
        model = _blog()
        model["items"]["posts"] = [{"id": "i_1", "fields": "nope"}]
        self.assertTrue(any("fields must be an object" in e
                            for e in validate_model(model)))

    def test_template_must_be_a_bool(self):
        model = _blog()
        model["pages"][1]["template"] = "yes"
        self.assertTrue(any("template must be true or false"
                            for e in validate_model(model)))

    def test_absent_collections_is_fine(self):
        model = _blog()
        del model["collections"]
        del model["items"]
        self.assertEqual(validate_model(model), [])


class CollectionSpecTests(support.Sandbox):

    def test_specs_registered(self):
        from wxb.registry import get
        for t in ("collection_list", "collection_item"):
            spec = get(t)
            self.assertIsNotNone(spec, t)
            self.assertEqual(spec.group, "Collections")
            self.assertTrue(spec.render and spec.label and spec.icon)

    def test_defaults_resolve_the_first_collection(self):
        model = _blog()
        node = default_block("collection_list", model)
        self.assertEqual(node["props"]["collection"], "posts")
        self.assertEqual(default_block("collection_list", {"pages": []})
                         ["props"]["collection"], "")
        self.assertEqual(default_block("collection_item", model)["props"]["collection"], "")

    def test_defaults_validate(self):
        model = _blog()
        node = default_block("collection_list", model)
        model["pages"][0]["blocks"] = [node]
        self.assertEqual(validate_model(model), [])

    def test_schema_carries_the_collections_summary(self):
        schema = build_schema()
        summary = schema["collections"]["summary"]
        self.assertTrue(schema["collections"]["enabled"])
        self.assertEqual(summary["export"]["drafts_exported"], False)
        self.assertEqual(summary["export"]["item_path"], "<collection>/<slug>/index.html")
        kinds = {k["key"] for k in summary["field_kinds"]}
        self.assertIn("richtext", kinds)
        self.assertIn("tags", summary["roles"])
        # byte-stable
        self.assertEqual(json.dumps(summary, sort_keys=True),
                         json.dumps(build_schema()["collections"]["summary"],
                                    sort_keys=True))


class CollectionPreviewTests(support.ServerCase):

    def test_item_preview(self):
        support.save_model(_blog())
        status, body = self.get("/preview/post.html?item=i_1")
        self.assertEqual(status, 200)
        self.assertIn("<title>Hello — Blog</title>", body.decode())
        self.assertIn("First post.", body.decode())

    def test_unknown_item_is_404(self):
        support.save_model(_blog())
        self.assertEqual(self.get("/preview/post.html?item=ghost")[0], 404)

    def test_template_page_without_an_item_still_renders(self):
        support.save_model(_blog())
        self.assertEqual(self.get("/preview/post.html")[0], 200)