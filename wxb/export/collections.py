"""The collection fan-out (plan 10.8): one item-template page in, a whole
section of static documents out.

For a collection `posts` with an item-template page and 12 PUBLISHED items:

    posts/<slug>/index.html      x12   one document per item
    posts/index.html                  the listing (collection_list, all items)
    posts/tag/<tag>/index.html        one listing per tag
    posts/feed.xml                      RSS 2.0, only when site.url is set
    search.json                         at the site root: every page + item
    search.js                           the same root: the vanilla search widget

DRAFTS ARE NEVER EXPORTED. That is the whole point of this module's filter: a
draft still lives in project.json and in every .wxb bundle (a bundle is a
backup, not a publication), but it must not reach a published file. The filter
is `collections.published_items` and it is applied to EVERY output below --
item pages, listings, tag pages, the feed and search.json -- because a draft
leaking through one of them would leak.

Everything here is deterministic: sorted names, stable ordering, no timestamps
in the documents, so re-exporting an unchanged site writes identical bytes.
"""

import json
import xml.etree.ElementTree as ET

from .. import const, collections as C
from ..export.seo import site_url
from ..render.page import render_page


def _depth_prefix(relpath):
    """The "../" chain a document at `relpath` needs to reach the site root."""
    parts = [p for p in relpath.split("/") if p][:-1]
    return "../" * len(parts)


def _render(model, page_key, relpath, item=None, collection=None):
    """Render one generated document with export-relative links."""
    base = _depth_prefix(relpath)
    return render_page(model, page_key, base, item=item, collection=collection,
                       doc_path=relpath).encode("utf-8")


def _listing_page(model, key, coll, tag_slug=None, page=0):
    """The synthetic listing page for a collection (or one tag of it, or one
    static slice of it).

    The model gets a temporary page carrying a collection_list block; the
    exporter renders it and throws the page away. Nothing is written back to
    project.json -- listings are generated, not authored, so a user cannot
    accidentally delete one by deleting a page.

    `settings` come from the user's own collection_list block when the model
    has one (that is how "paginate this blog 10 at a time" is expressed), so a
    generated listing looks like the one the author put on their page."""
    own = C.listing_block(model, key) or {}
    props = {"collection": key, "sort": own.get("sort", "date"),
             "limit": own.get("limit", 0), "layout": own.get("layout", "list"),
             "date_format": own.get("date_format", "medium"),
             "paginate": bool(own.get("paginate")), "page": page}
    if tag_slug:
        props["tag"] = tag_slug
    slug = ("_" + tag_slug) if tag_slug else ""
    page_obj = {"key": "_list_" + key + slug + ("_p%d" % page if page else ""),
                "title": (coll.get("label") or key.title())
                         + ((" / " + tag_slug) if tag_slug else ""),
                "blocks": [{"id": "b_list", "type": "collection_list", "props": props}]}
    out = dict(model)
    out["pages"] = list(model.get("pages") or []) + [page_obj]
    return out, page_obj["key"]


def _page_export_names(model):
    """The paths the authored pages already claim, so the generated listing can
    step aside instead of overwriting one."""
    from .. import const, text
    out = set()
    for p in model.get("pages", []) if isinstance(model.get("pages"), list) else []:
        if not isinstance(p, dict) or C.is_template_page(p):
            continue
        key = str(p.get("key") or "")
        if const.PAGE_KEY_RE.match(key):
            out.add(text.export_name(model, key))
    return out


def _slice_count(items, limit, paginate):
    """How many static slices a listing needs. 1 when it is not paginated."""
    if not paginate or not limit:
        return 1
    return max(1, -(-len(items) // limit))


def _unique_slugs(model, key, items):
    """[(item, slug)] with colliding slugs disambiguated by the item id.

    Two items may legitimately carry the same slug field (a copy-paste, or a
    hand-edited file); without this the second would silently overwrite the
    first in the export, and the zip would carry two members of one name."""
    seen = {}
    out = []
    for item in items:
        slug = C.item_slug(model, key, item)
        if slug in seen:
            # the id suffix goes through slugify: item ids are only checked
            # for being a non-empty string, and a raw id ("../../OUTSIDE")
            # interpolated here escapes the export directory.
            suffix = C.slugify(str(item.get("id") or "")) or str(len(seen))
            slug = "%s-%s" % (slug, suffix)
            n = 1
            while slug in seen:
                slug = "%s-%s-%d" % (C.item_slug(model, key, item), suffix, n)
                n += 1
        seen[slug] = item
        out.append((item, slug))
    return out


def collection_files(model):
    """[(name, bytes)] appended to the export map. Empty for a model with no
    collections -- which is what keeps every existing fixture's export
    byte-identical."""
    out = []
    search = []
    taken = _page_export_names(model)
    for coll in C.collections_of(model):
        key = coll.get("key")
        tpl = C.template_page(model, key)
        items = C.sort_items(model, key, C.published_items(model, key), "date")
        if tpl is not None:
            for item, slug in _unique_slugs(model, key, items):
                relpath = C.item_url(key, slug)
                out.append((relpath, _render(model, tpl.get("key"), relpath,
                                             item=item, collection=coll)))
                search.append(_search_entry(model, key, item, relpath))
        if not items and tpl is None:
            continue
        if "%s/index.html" % key in taken:
            # an authored page already owns this path (dirs-style URL for a page
            # keyed like the collection): the author's page wins, the generated
            # listing is dropped rather than silently overwriting it.
            continue
        # The listing: every published item, whether or not there is a template.
        # Paginated, it becomes one document per static slice -- a query string
        # cannot page a folder of .html files.
        own = C.listing_block(model, key) or {}
        pages = _slice_count(items, own.get("limit", 0), bool(own.get("paginate")))
        for i, relpath in enumerate(C.slice_paths(key, pages)):
            listing_model, listing_key = _listing_page(model, key, coll, page=i)
            out.append((relpath, _render(listing_model, listing_key, relpath,
                                         collection=coll)))
        for tag, slug in _all_tags(model, key, items):
            tag_model, tag_key = _listing_page(model, key, coll, tag_slug=slug)
            relpath = "%s/tag/%s/index.html" % (key, slug)
            out.append((relpath, _render(tag_model, tag_key, relpath, collection=coll)))
        feed = feed_xml(model, key, items)
        if feed is not None:
            out.append(("%s/feed.xml" % key, feed))
    if search:
        out.append(("search.json", search_json(search)))
        out.append(("search.js", search_js()))
    return out


SEARCH_JS = """/* wxb static search -- pairs with search.json at the site root. No deps.
 *
 * Usage:
 *   <input data-wxb-search placeholder="Search">   <- any input is auto-bound
 *   <div data-wxb-search-results></div>            <- optional results host
 *   <script src="search.js"></script>
 *
 * Or drive it yourself:  wxbSearch("query") -> [{title, url, score}]
 * Fetches search.json once, lazily, on the first query.
 */
(function () {
  var rows = null;
  function load() {
    return rows || (rows = fetch('search.json').then(function (r) { return r.json(); }));
  }
  function tokens(q) {
    return String(q || '').toLowerCase().split(/\\s+/).filter(Boolean);
  }
  function count(hay, needle) {
    var n = 0, at = 0;
    while ((at = hay.indexOf(needle, at)) >= 0) { n += 1; at += needle.length; }
    return n;
  }
  window.wxbSearch = function (q) {
    var ts = tokens(q);
    if (!ts.length) return [];
    return (rows || []).map(function (row) {
      var t = String(row.title || '').toLowerCase();
      var x = String(row.text || '').toLowerCase();
      var score = 0;
      for (var i = 0; i < ts.length; i++) {
        /* every token must match somewhere; a title hit weighs more */
        if (t.indexOf(ts[i]) < 0 && x.indexOf(ts[i]) < 0) { score = 0; break; }
        score += count(t, ts[i]) * 3 + count(x, ts[i]);
      }
      return { title: row.title, url: row.url, score: score };
    }).filter(function (r) { return r.score > 0; })
      .sort(function (a, b) { return b.score - a.score || (a.url < b.url ? -1 : 1); });
  };
  function paint(host, results, q) {
    if (!host) return;
    host.innerHTML = '';
    if (!q) return;
    if (!results.length) { host.textContent = 'No matches for “' + q + '”'; return; }
    var ul = document.createElement('ul');
    results.forEach(function (r) {
      var li = document.createElement('li');
      var a = document.createElement('a');
      a.href = r.url; a.textContent = r.title;
      li.appendChild(a); ul.appendChild(li);
    });
    host.appendChild(ul);
  }
  document.addEventListener('DOMContentLoaded', function () {
    var inputs = document.querySelectorAll('[data-wxb-search]');
    if (!inputs.length) return;
    var host = document.querySelector('[data-wxb-search-results]');
    for (var i = 0; i < inputs.length; i++) {
      (function (input) {
        input.addEventListener('input', function () {
          var q = input.value;
          load().then(function (data) {
            rows = data;
            paint(host, window.wxbSearch(q), q);
          });
        });
      })(inputs[i]);
    }
  });
})();
"""


def search_js():
    """The vanilla search widget, emitted once next to search.json (only when
    the model actually has collections). Bytes are fixed, so re-exports stay
    identical."""
    return SEARCH_JS.encode("utf-8")


def _all_tags(model, key, items):
    """[(label, slug)] for every tag any published item carries, sorted by slug
    so tag pages are emitted in a stable order. The label is the first spelling
    seen; the slug is what the folder is named."""
    found = {}
    for item in items:
        for label, slug in C.item_tags(model, key, item):
            found.setdefault(slug, label)
    return [(label, slug) for slug, label in sorted(found.items())]


def _search_entry(model, key, item, relpath):
    """One search.json record. `text` is the item's body with the markup a
    richtext field would have produced stripped out -- search matches words,
    not tags."""
    coll = C.get_collection(model, key)
    body = C.field(item, C.body_field(coll)) if coll else ""
    return {"title": C.item_title(model, key, item),
            "url": relpath,
            "date": C.sort_key_date(C.item_date(model, key, item)) or None,
            "text": _plain(body)[:2000]}


def _plain(value):
    """Strip markdown-lite markup and tags for the search index."""
    s = const.BOLD_RE.sub(r"\1", str(value or ""))
    s = const.EM_RE.sub(r"\1", s)
    s = const.MD_LINK_RE.sub(r"\1", s)
    return " ".join(s.split())


def search_json(entries):
    """search.json bytes: a flat, sorted list. Deterministic (sorted by url) so
    two exports of the same site are byte-identical."""
    clean = [e for e in entries if e.get("title")]
    clean.sort(key=lambda e: e["url"])
    return (json.dumps(clean, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def feed_xml(model, key, items):
    """RSS 2.0 for one collection, or None when site.url is not set (a feed of
    relative links is useless to a reader, and advertising one in the sitemap
    would be a lie). Newest first; deterministic; XML-escaped by ElementTree."""
    url = site_url(model)
    if not url:
        return None
    coll = C.get_collection(model, key)
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    site_name = str(meta.get("name") or "Site")

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    _sub(channel, "title", "%s — %s" % (site_name, (coll or {}).get("label") or key))
    _sub(channel, "link", url + "/" + key + "/")
    _sub(channel, "description",
         "%s — %s" % (site_name, (coll or {}).get("label") or key))
    for item in items:
        slug = C.item_slug(model, key, item)
        relpath = C.item_url(key, slug)
        entry = ET.SubElement(channel, "item")
        _sub(entry, "title", C.item_title(model, key, item))
        _sub(entry, "link", "%s/%s" % (url, relpath))
        _sub(entry, "guid", "%s/%s" % (url, relpath))
        date = C.item_date(model, key, item)
        iso = C.format_date(date, "iso")
        if iso:
            # RSS wants RFC-822; a bare date is accepted by every reader we
            # care about and avoids inventing a timezone the author never set.
            _sub(entry, "pubDate", iso)
        body = C.field(item, C.body_field(coll)) if coll else ""
        if body:
            _sub(entry, "description", _plain(body)[:1000])
    ET.indent(rss, space="  ")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="utf-8") \
        + b"\n"


def _sub(parent, tag, value):
    el = ET.SubElement(parent, tag)
    el.text = str(value)
    return el