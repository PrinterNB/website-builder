"""Collection block types: collection_list and collection_item (plan 10.8).

`collection_list` renders a set of items as links; `collection_item` renders
the ONE item a template page is standing for. Both read the model through
wxb/collections.py so the exporter, the listing and the feed all agree on
ordering, slugs and draft filtering.

DRAFTS: `collection_list` exports published items only -- the same filter the
exporter applies, so a listing can never advertise a page that was never
written. In the EDITOR the draft is still visible (chipped), because hiding it
there would make it uneditable.
"""

from html import escape as html_escape
from urllib.parse import quote

from .. import collections as C
from .. import text as T
from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of

_md, esc = T._md, T.esc
chip = T.chip

_SORTS = (("date", "Newest first"), ("title", "Title A-Z"))
_LAYOUTS = (("list", "List"), ("grid", "Grid"))
_DATE_STYLES = (("iso", "2026-03-14"), ("long", "14 March 2026"),
                ("medium", "Mar 14, 2026"), ("off", "No date"))
_DATE_STYLE_KEYS = tuple(k for k, _ in _DATE_STYLES)


def _collection_key(p, ctx):
    """The collection a block reads: its own `collection` prop, else the page's
    (an item template's collection_item needs no prop at all)."""
    key = p.get("collection")
    if isinstance(key, str) and key:
        return key
    coll = getattr(ctx, "collection", None)
    if isinstance(coll, dict) and isinstance(coll.get("key"), str):
        return coll["key"]
    return ""


def _item_href(model, key, item, ctx):
    """The link to one item's page.

    Export: relative to wherever this document lands, because item pages live
    at "<collection>/<slug>/index.html" and the listing may sit at the site
    root or inside the collection folder.
    Preview: the item-template page with ?item=, which is how the editor shows
    one item without exporting anything."""
    slug = C.item_slug(model, key, item)
    if T.is_preview_base(ctx.base):
        # No item pages exist in preview: link to the template page with the
        # item id, which is how the editor shows one item in the canvas.
        tpl = C.template_page(model, key)
        tpl_key = tpl.get("key") if tpl else None
        if tpl_key:
            return "%s%s.html?item=%s" % (ctx.base, tpl_key,
                                          quote(str(item.get("id") or ""), safe=""))
        return None
    return C.relative_href(_doc_dir(ctx), C.item_url(key, slug))


def _doc_dir(ctx):
    """The directory the current document lives in, site-root relative."""
    path = getattr(ctx, "doc_path", None)
    if not path:
        return ""
    parts = [p for p in str(path).split("/") if p]
    return "/".join(parts[:-1])


def _date_html(model, key, item, style):
    raw = C.item_date(model, key, item)
    shown = C.format_date(raw, style)
    if not shown:
        return ""
    # <time datetime> keeps the machine-readable value even when the display
    # format is prose; the value is escaped like any other attribute.
    iso = C.format_date(raw, "iso")
    attr = ' datetime="%s"' % html_escape(iso, quote=True) if iso else ""
    return '<time class="wb-coll-date"%s>%s</time>' % (attr, esc(shown))


def _tags_html(model, key, item, ctx):
    tags = C.item_tags(model, key, item)
    if not tags:
        return ""
    cells = []
    for label, _slug in tags:
        cells.append('<span class="wb-coll-tag">%s</span>' % esc(label))
    return '<span class="wb-coll-tags">%s</span>' % "".join(cells)


def _hero_html(model, key, item, ctx, coll):
    """The item's hero image, when it has one and it is actually on disk."""
    asset = ((item or {}).get("fields") or {}).get(C.hero_field(coll))
    asset = asset if isinstance(asset, str) else ""
    if not asset or not T.asset_on_disk(asset):
        return ""
    return ('<img class="wb-coll-hero" loading="lazy" src="%s" alt="%s">'
            % (html_escape(T.asset_href(asset, ctx.base), quote=True),
               esc(C.item_title(model, key, item))))


def r_collection_list(node, ctx):
    """A linked list (or grid) of a collection's published items."""
    p = props_of(node)
    key = _collection_key(p, ctx)
    coll = C.get_collection(ctx.model, key)
    if coll is None:
        return chip("unknown collection: %s" % (key or "?"))

    sort = p.get("sort") if p.get("sort") in ("date", "title") else "date"
    layout = p.get("layout") if p.get("layout") in ("list", "grid") else "list"
    style = p.get("date_format") if p.get("date_format") in _DATE_STYLE_KEYS else "medium"
    limit = p.get("limit")
    try:
        limit = int(limit) if limit is not None and limit != "" else 0
    except (TypeError, ValueError):
        limit = 0
    limit = max(0, min(200, limit))

    items = C.sort_items(ctx.model, key, C.published_items(ctx.model, key), sort)
    # A tag listing (written by the exporter at <coll>/tag/<tag>/) pins the tag;
    # a user-authored list never sets it.
    tag = p.get("tag")
    if isinstance(tag, str) and tag:
        items = [it for it in items
                 if any(slug == tag for _label, slug in C.item_tags(ctx.model, key, it))]
    if not items:
        return chip("no published items in %s" % key)

    # Pagination is STATIC: a query string cannot page a folder of .html files,
    # so the exporter writes one document per slice and this block links
    # between them. `page` is 0-based and only the exporter ever sets it.
    page = _int_prop(p.get("page"), 0)
    paginate = bool(p.get("paginate")) and limit > 0
    if paginate:
        pages = max(1, -(-len(items) // limit))
        page = max(0, min(page, pages - 1))
        items = items[page * limit:(page + 1) * limit]
    elif limit:
        items = items[:limit]
    else:
        pages = 1

    title_name = C.title_field(coll)
    out = ['<div class="wb-coll wb-coll-%s">%s</div>' % (layout, "".join(
        _list_cell(ctx.model, key, coll, it, ctx, style, title_name) for it in items))]
    if paginate and pages > 1:
        out.append(_pager(ctx, key, page, pages))
    return "".join(out)


def _int_prop(value, fallback):
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def _pager(ctx, key, page, pages):
    """Older/newer links between the static slices. Only meaningful in an
    export: in preview there are no slice documents to link to."""
    if T.is_preview_base(ctx.base):
        return ""
    paths = C.slice_paths(key, pages)
    cells = []
    if page > 0:
        cells.append('<a class="wb-coll-pager-link" rel="prev" href="%s">Newer</a>'
                     % html_escape(C.relative_href(_doc_dir(ctx), paths[page - 1]),
                                   quote=True))
    if page < pages - 1:
        cells.append('<a class="wb-coll-pager-link" rel="next" href="%s">Older</a>'
                     % html_escape(C.relative_href(_doc_dir(ctx), paths[page + 1]),
                                   quote=True))
    if not cells:
        return ""
    return '<nav class="wb-coll-pager">%s</nav>' % "".join(cells)


def _list_cell(model, key, coll, item, ctx, style, title_name):
    href = _item_href(model, key, item, ctx)
    title = C.field(item, title_name) or item.get("id") or "Untitled"
    inner = ['<span class="wb-coll-title">%s</span>' % esc(title)]
    date = _date_html(model, key, item, style)
    if date:
        inner.append(date)
    tags = _tags_html(model, key, item, ctx)
    if tags:
        inner.append(tags)
    body = '<span class="wb-coll-meta">%s</span>' % "".join(inner)
    if href is None:
        # no item-template page: the item exists but has nowhere to go
        return '<div class="wb-coll-item">%s</div>' % body
    return ('<a class="wb-coll-item" href="%s">%s</a>'
            % (html_escape(href, quote=True), body))


def r_collection_item(node, ctx):
    """The ONE item a template page stands for: hero, title, date, tags, body.

    Blocks that want finer control stay as ordinary blocks with `ref` bindings
    (see render/refs.py); this is the one-block version."""
    if ctx.item is None:
        return chip("collection_item outside an item template")
    key = _collection_key(props_of(node), ctx)
    coll = C.get_collection(ctx.model, key)
    if coll is None:
        return chip("unknown collection: %s" % (key or "?"))
    item = ctx.item
    p = props_of(node)
    style = p.get("date_format") if p.get("date_format") in _DATE_STYLE_KEYS else "medium"

    out = ['<article class="wb-coll-item-page" data-wb-item="%s">'
           % esc(item.get("id") or "")]
    hero = _hero_html(ctx.model, key, item, ctx, coll)
    if hero:
        out.append(hero)
    out.append("<h1>%s</h1>" % esc(C.item_title(ctx.model, key, item)))
    meta = []
    date = _date_html(ctx.model, key, item, style)
    if date:
        meta.append(date)
    tags = _tags_html(ctx.model, key, item, ctx)
    if tags:
        meta.append(tags)
    if meta:
        out.append('<div class="wb-coll-meta">%s</div>' % "".join(meta))
    body = C.field(item, C.body_field(coll))
    if body:
        out.append('<div class="wb-coll-body">%s</div>'
                   % _md(esc(body), ctx.model, ctx.base))
    out.append("</article>")
    return "".join(out)


register(BlockSpec(type="collection_list", label="Collection list", icon="features",
                   group="Collections", order=10,
                   blurb="A linked list of a collection's published items",
                   render=r_collection_list,
                   fields=(
                       FieldSpec("collection", "slug", "Collection",
                                 options_from="collections", required=True,
                                 help="Which collection to list"),
                       FieldSpec("sort", "enum", "Sort", default="date",
                                 options=_SORTS),
                       FieldSpec("limit", "int", "Limit", default=0, min=0, max=200,
                                 help="0 = every published item"),
                       FieldSpec("paginate", "bool", "Paginate", default=False,
                                 help="Slices the list into static pages of `limit` "
                                      "items with Older/Newer links. A query string "
                                      "cannot page a folder of .html files, so the "
                                      "exporter writes one document per slice."),
                       FieldSpec("page", "int", "Page", default=0, min=0,
                                 advanced=True,
                                 help="Set by the exporter for each generated slice; "
                                      "leave at 0."),
                       FieldSpec("layout", "enum", "Layout", default="list",
                                 group="Style", options=_LAYOUTS),
                       FieldSpec("date_format", "enum", "Date format", default="medium",
                                 group="Style", options=_DATE_STYLES),
                   )))
register(BlockSpec(type="collection_item", label="Collection item", icon="about",
                   group="Collections", order=20,
                   blurb="Renders the item this template page stands for",
                   render=r_collection_item,
                   fields=(
                       FieldSpec("collection", "slug", "Collection",
                                 options_from="collections",
                                 help="Left empty: the page's own collection"),
                       FieldSpec("date_format", "enum", "Date format", default="medium",
                                 group="Style", options=_DATE_STYLES),
                   )))