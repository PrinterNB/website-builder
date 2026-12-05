"""CMS collections (plan 10.8): the lenient reads over model.collections and
model.items, and the conventions every renderer and the exporter share.

    "collections": [{
        "key": "posts", "label": "Posts", "singular": "Post",
        "slug_field": "slug", "date_field": "date", "draft_field": "draft",
        "fields": [{"key": "title", "kind": "text", "required": true}, ...]
    }]
    "items": {"posts": [{"id": "i_1", "fields": {"title": "Hello", ...}}]}

Nothing here migrates and nothing here raises: a hand-edited project.json with
a half-written collection must still render (as chips), never crash. The
exporter and the two collection blocks are the only callers.
"""

import re

from . import const

# Conventional item fields. A collection that names its own wins; otherwise the
# first field of the matching kind does; otherwise the conventional name.
_TITLE_NAMES = ("title", "name", "heading")
_BODY_KINDS = ("richtext", "textarea", "text")
_TAG_NAMES = ("tags", "topics", "labels")

_SLUG_BAD_RE = re.compile(r"[^a-z0-9]+")


def _pages(model):
    return [p for p in (model or {}).get("pages", []) if isinstance(p, dict)]


def collections_of(model):
    """model["collections"] read leniently: only well-shaped dicts survive, and
    each carries a `key` matching the page-key regex."""
    out = []
    seen = set()
    for c in (model or {}).get("collections", []) if isinstance((model or {}).get("collections"), list) else []:
        if not isinstance(c, dict):
            continue
        key = c.get("key")
        if not isinstance(key, str) or not const.PAGE_KEY_RE.match(key) or key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def get_collection(model, key):
    """The collection named `key`, or None."""
    for c in collections_of(model):
        if c.get("key") == key:
            return c
    return None


def collection_keys(model):
    return {c.get("key") for c in collections_of(model)}


def template_page(model, key):
    """The item-template page for collection `key`: a page carrying both
    "collection": key and "template": true. Item templates are EXCLUDED from
    the normal export page loop -- the exporter renders one document per item
    instead."""
    for p in _pages(model):
        if p.get("collection") == key and p.get("template") is True:
            return p
    return None


def is_template_page(page):
    """True for a page the exporter must not write as-is."""
    return isinstance(page, dict) and page.get("template") is True


def fields_of(coll):
    fs = (coll or {}).get("fields")
    return [f for f in fs if isinstance(f, dict) and isinstance(f.get("key"), str)] \
        if isinstance(fs, list) else []


def field_kind(coll, key):
    for f in fields_of(coll):
        if f.get("key") == key:
            kind = f.get("kind")
            return str(kind) if isinstance(kind, str) else "text"
    return None


def _named(coll, names, kinds=None):
    """First declared field whose key is in `names` (and, when given, whose
    kind is in `kinds`); then the first declared field of any of `kinds`."""
    fs = fields_of(coll)
    for name in names:
        for f in fs:
            if f.get("key") == name and (kinds is None or field_kind(coll, name) in kinds):
                return name
    if kinds:
        for f in fs:
            if field_kind(coll, f.get("key")) in kinds:
                return f.get("key")
    return None


def title_field(coll):
    return _named(coll, _TITLE_NAMES, ("text", "richtext")) or "title"


def body_field(coll):
    return _named(coll, ("body", "content", "text"), _BODY_KINDS) or "body"


def hero_field(coll):
    return _named(coll, ("hero", "image", "cover"), ("asset",)) or "hero"


def tags_field(coll):
    return _named(coll, _TAG_NAMES, ("strings",)) or "tags"


def date_field(coll):
    f = coll.get("date_field")
    if isinstance(f, str) and field_kind(coll, f) is not None:
        return f
    return _named(coll, ("date", "published", "created"), ("date",)) or "date"


def slug_field(coll):
    f = coll.get("slug_field")
    if isinstance(f, str) and field_kind(coll, f) is not None:
        return f
    return "slug"


def draft_field(coll):
    f = coll.get("draft_field")
    if isinstance(f, str) and field_kind(coll, f) is not None:
        return f
    return "draft"


def items_of(model, key):
    """model["items"][key] read leniently: a list of {id, fields} dicts. Items
    with no id get a positional one so the exporter still has a stable handle."""
    items = (model or {}).get("items")
    if not isinstance(items, dict):
        return []
    out = []
    for i, it in enumerate(items.get(key) or []):
        if not isinstance(it, dict):
            continue
        iid = it.get("id")
        out.append({"id": iid if isinstance(iid, str) and iid else "i_%d" % (i + 1),
                    "fields": it.get("fields") if isinstance(it.get("fields"), dict) else {}})
    return out


def field(item, name):
    """One item field, string-coerced. Lists join with ", " (tags read as
    prose), bools as true/false, None as ""."""
    fields = (item or {}).get("fields") if isinstance(item, dict) else None
    value = fields.get(name) if isinstance(fields, dict) else None
    return coerce(value)


def coerce(value):
    """Any item value -> the string a renderer puts in the document."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ", ".join(coerce(v) for v in value if coerce(v) != "")
    if isinstance(value, dict):
        return ""
    return str(value)


def is_draft(coll, item):
    """Draft filtering. NOTE: a draft is still inside project.json and inside
    every .wxb bundle -- what this guarantees is that a draft never reaches an
    EXPORTED file. Filtering happens in the exporter, and only there: the
    editor must still be able to see and edit drafts."""
    name = draft_field(coll)
    if not name:
        return False
    value = ((item or {}).get("fields") or {}).get(name)
    if isinstance(value, str):
        return value.strip().lower() not in ("", "false", "0", "no")
    return bool(value)


def published_items(model, key):
    """The items that may be exported: everything whose draft field is falsy."""
    coll = get_collection(model, key)
    if coll is None:
        return []
    return [it for it in items_of(model, key) if not is_draft(coll, it)]


def slugify(value):
    """A URL-safe slug: lowercase, [a-z0-9-], no leading/trailing dash."""
    s = _SLUG_BAD_RE.sub("-", str(value or "").strip().lower()).strip("-")
    return s[:60]


def item_slug(model, key, item):
    """The item's URL segment: its slug field, else its title, else its id."""
    coll = get_collection(model, key)
    if coll is not None:
        value = slugify(field(item, slug_field(coll)))
        if value:
            return value
    value = slugify(field(item, title_field(coll) if coll else "title"))
    return value or slugify((item or {}).get("id")) or "item"


def item_title(model, key, item):
    coll = get_collection(model, key)
    name = title_field(coll) if coll else "title"
    return field(item, name) or (item or {}).get("id") or "Untitled"


def item_url(key, slug):
    """Where an item page lands in the export: "<collection>/<slug>/index.html"."""
    return "%s/%s/index.html" % (key, slug or "item")


def item_tags(model, key, item):
    """The item's tags: a strings field, or a comma-separated string in one
    that looks like it. Each tag is slugified for the URL and kept as-written
    for display."""
    coll = get_collection(model, key)
    if coll is None:
        return []
    raw = ((item or {}).get("fields") or {}).get(tags_field(coll))
    if isinstance(raw, str):
        raw = [t.strip() for t in raw.split(",")]
    if not isinstance(raw, list):
        return []
    out, seen = [], set()
    for t in raw:
        text = coerce(t).strip()
        slug = slugify(text)
        if text and slug and slug not in seen:
            seen.add(slug)
            out.append((text, slug))
    return out


_DATE_RE = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December")
_MON_ABBR = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def item_date(model, key, item):
    """The item's date as stored (a string). "" when there is none."""
    coll = get_collection(model, key)
    return field(item, date_field(coll) if coll else "date").strip()


def format_date(value, style="medium"):
    """Render a stored date string. Only YYYY-MM-DD (optionally followed by a
    time) is reformatted -- anything else is shown as written, because guessing
    a date format is how sites end up publishing "3rd of tomorrow"."""
    raw = str(value or "").strip()
    if not raw or style == "off":
        return ""
    m = _DATE_RE.match(raw)
    if not m:
        return raw
    year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        return raw
    if style == "iso":
        return raw[:10]
    if style == "long":
        return "%d %s %d" % (day, _MONTHS[month - 1], year)
    return "%s %d, %d" % (_MON_ABBR[month - 1], day, year)


def listing_block(model, key):
    """The first `collection_list` block bound to collection `key`, searched in
    page order and through container children.

    The generated listing (<collection>/index.html) takes its settings from
    this block: a user who drops a collection list on their Blog page and sets
    a limit there is also setting how the generated listing is sliced. None
    when the model has no such block."""
    def walk(nodes, depth):
        if not isinstance(nodes, list) or depth > 12:
            return None
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if n.get("type") == "collection_list":
                p = n.get("props") if isinstance(n.get("props"), dict) else n
                if p.get("collection") == key:
                    return p
            found = walk(n.get("children"), depth + 1)
            if found is not None:
                return found
        return None

    for p in (model or {}).get("pages", []) if isinstance((model or {}).get("pages"), list) else []:
        if not isinstance(p, dict):
            continue
        found = walk(p.get("blocks"), 0)
        if found is not None:
            return found
    return None


def slice_paths(key, count):
    """The export paths of every slice of a paginated listing: slice 1 is the
    listing itself, the rest live under <collection>/page/<n>/."""
    out = ["%s/index.html" % key]
    for n in range(2, count + 1):
        out.append("%s/page/%d/index.html" % (key, n))
    return out


def relative_href(from_dir, to_path):
    """Rewrite a site-root-relative path as a link usable from `from_dir`.

    The exporter writes item pages at "<collection>/<slug>/index.html" and the
    listing at "<collection>/index.html", so a listing on the home page links
    to "posts/hello/index.html" while the listing INSIDE posts/ links to
    "hello/index.html". One helper, both cases, no "../" soup by hand."""
    to_parts = [p for p in str(to_path or "").split("/") if p]
    from_parts = [p for p in str(from_dir or "").split("/") if p]
    i = 0
    # stop one short of the end: the last segment is the file, never a directory
    while i < len(from_parts) and i < len(to_parts) - 1 and from_parts[i] == to_parts[i]:
        i += 1
    return "/".join([".."] * (len(from_parts) - i) + to_parts[i:])


def sort_key_date(item_date_value):
    """Sortable key for a date string: the ISO prefix, else the empty string,
    so undated items sort together at one end instead of interleaving."""
    m = _DATE_RE.match(str(item_date_value or "").strip())
    return m.group(0) if m else ""


def sort_items(model, key, items, sort="date"):
    """Deterministic ordering. date: newest first, undated last. title: A-Z.
    Ties always break on title then id, so the exporter, the listing and the
    feed can never disagree about what "newest" means."""
    coll = get_collection(model, key)
    tname = title_field(coll) if coll else "title"
    tie = lambda it: (field(it, tname).lower(), it.get("id") or "")  # noqa: E731
    if sort == "title":
        return sorted(items, key=tie)
    dname = date_field(coll) if coll else "date"
    # two stable passes: tie-break first, then the date descending. Python's
    # sort is stable, so the tie-break survives and undated items ("") land last.
    ordered = sorted(items, key=tie)
    return sorted(ordered, key=lambda it: sort_key_date((it.get("fields") or {}).get(dname)),
                  reverse=True)