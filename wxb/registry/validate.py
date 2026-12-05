"""Model validation at POST /api/project time.

v2-aware: block field reads go through props first and fall back to flat keys,
so both v2 nodes and hand-written v1-shaped blocks validate. (Phase 1 keeps
the hand-written per-type branches; the registry takes these over in Phase 3
when every type carries FieldSpecs.)"""

from .. import const, text
from ..render.css import hex_ok
from ..render.ctx import MAX_DEPTH

safe_url = text.safe_url

# Structural placement (plan 7.3): None means "page root".
_PARENT_RULES = {
    "section": (None,),                       # page root only
    "column": ("columns",),                   # inside a columns block only
    "columns": (None, "section", "container", "column"),
    "container": (None, "section", "container", "column"),
}


def _validate_children(node, t, where, asset_names, errors, parent_type, depth,
                       coll_names=()):
    """Recursive validation for container blocks: child_kinds, placement and
    the depth cap (a hand-corrupted file must not cause RecursionError)."""
    kids = node.get("children")
    if not isinstance(kids, list):
        errors.append("%s.children must be a list" % where)
        return
    if depth > MAX_DEPTH:
        errors.append("%s nests deeper than %d levels" % (where, MAX_DEPTH))
        return
    if t == "columns":
        for ki, k in enumerate(kids):
            if not isinstance(k, dict) or k.get("type") != "column":
                errors.append('columns %s child #%d must be a column block' % (where, ki + 1))
    _validate_blocks(kids, where, asset_names, errors, parent_type=t, depth=depth + 1,
                     coll_names=coll_names)


def _validate_blocks(blocks, where, asset_names, errors, parent_type=None, depth=0,
                     coll_names=()):
    from . import get as _get_spec
    for bi, b in enumerate(blocks or []):
        if not isinstance(b, dict):
            continue
        t = b.get("type")
        spec = _get_spec(t)
        if spec is not None and spec.container:
            bwhere = "%s container #%d" % (where, bi + 1)
            allowed = _PARENT_RULES.get(t)
            if allowed is not None and parent_type not in allowed:
                allowed_s = "the page root" if allowed == (None,) else " / ".join(
                    "a %s" % a for a in allowed if a)
                errors.append("%s (%s) can only sit in %s" % (bwhere, t, allowed_s))
            _validate_children(b, t, bwhere, asset_names, errors, t, depth, coll_names)


def _view(b):
    """The mapping a block's fields live in: props for v2 nodes, the block
    itself for flat v1-shaped dicts (and header/footer buttons, which are
    never nodes)."""
    p = b.get("props")
    return p if isinstance(p, dict) else b


def validate_button(b, where, errors):
    """Every button (blocks + header/footer/override rows) needs a label and a
    target. A dead "to" key is NOT an error here -- it renders as a visible
    broken-link chip, like dead [x](to:key) links."""
    if not isinstance(b, dict):
        errors.append("%s must be an object" % where)
        return
    label = b.get("label")
    if not isinstance(label, str) or label.strip() == "":
        errors.append("%s needs a label (the text shown on the button)" % where)
    to, url = b.get("to"), b.get("url")
    has_to = isinstance(to, str) and to.strip() != ""
    has_url = isinstance(url, str) and url.strip() != ""
    if not has_to and not has_url:
        errors.append('%s needs a link target: give it "to" (a page key) or "url" (a web link)' % where)
    anchor = b.get("anchor")
    if anchor is not None and has_to and (not isinstance(anchor, str) or not const.PAGE_KEY_RE.match(anchor)):
        errors.append('%s anchor must match ^[a-z][a-z0-9-]{0,31}$ (got: %r)' % (where, anchor))


def validate_block(b, where, asset_names, errors, coll_names=()):
    """Per-block validation shared by page blocks and design blocks. Strict
    where the schema pins a value (a bad value is rejected at POST time);
    lenient elsewhere because the renderers chip/clamp anyway -- hand-edited
    project.json must still never crash.

    `coll_names` is the set of declared collection keys; a collection block
    pointing at one that does not exist is rejected, because there is nothing
    for it to render and the failure would otherwise be a silent chip."""
    if not isinstance(b, dict):
        errors.append("%s must be an object" % where)
        return
    t = b.get("type")
    f = _view(b)
    if t in ("button", "image_button"):
        validate_button(f, where, errors)
    elif t == "strip":
        bg = f.get("bg")
        if bg is not None and not hex_ok(bg):
            errors.append('%s.bg must be #rgb or #rrggbb (got: %r)' % (where, bg))
        for field, allowed in (("height", ("low", "medium", "tall")), ("align", ("left", "center", "right"))):
            if field in f and f[field] is not None and f[field] not in allowed:
                errors.append("%s.%s must be %s (got: %r)" % (where, field, "|".join(allowed), f[field]))
        if f.get("text") is not None and not isinstance(f["text"], str):
            errors.append("%s.text must be a string" % where)
    elif t == "gallery":
        names = f.get("assets")
        if not isinstance(names, list):
            errors.append("%s.assets must be a list of asset names" % where)
        else:
            for n in names:
                if not isinstance(n, str) or n not in asset_names:
                    errors.append('gallery %s references an asset not in model.assets: %r' % (where, n))
        cols = f.get("columns", 3)
        if cols not in (2, 3, 4):
            errors.append("%s.columns must be 2, 3 or 4 (got: %r)" % (where, cols))
        if f.get("caption") is not None and not isinstance(f["caption"], str):
            errors.append("%s.caption must be a string" % where)
    elif t == "box":
        v = f.get("variant")
        if v is not None and v not in ("outline", "filled", "soft"):
            errors.append("%s.variant must be outline|filled|soft (got: %r)" % (where, v))
        if f.get("title") is not None and not isinstance(f["title"], str):
            errors.append("%s.title must be a string" % where)
        if f.get("lines") is not None and not isinstance(f["lines"], list):
            errors.append("%s.lines must be a list" % where)
    elif t == "list":
        if not isinstance(f.get("items"), list):
            errors.append("%s.items must be a list" % where)
        if "ordered" in f and f["ordered"] is not None and not isinstance(f["ordered"], bool):
            errors.append("%s.ordered must be true or false (got: %r)" % (where, f["ordered"]))
    elif t == "video":
        if safe_url(f.get("url")) is None:
            errors.append("%s.url must be a non-empty http(s)-safe link" % where)
        if f.get("title") is not None and not isinstance(f["title"], str):
            errors.append("%s.title must be a string" % where)
    elif t == "anchor":
        name = f.get("name")
        if not isinstance(name, str) or not const.PAGE_KEY_RE.match(name):
            errors.append('%s.name must match ^[a-z][a-z0-9-]{0,31}$ (got: %r)' % (where, name))
    elif t == "form":
        _validate_form(f, where, errors)
    elif t in ("collection_list", "collection_item"):
        _validate_collection_block(t, f, where, errors, coll_names)
    # unknown block types stay unvalidated on purpose: they render as visible chips


def _validate_collection_block(t, f, where, errors, coll_names):
    """A collection block must name a collection that exists. An EMPTY key is
    allowed on collection_item (it means "the page's own collection"), and
    allowed on collection_list only when the model declares no collections at
    all -- otherwise a typo would ship a page of chips instead of an error."""
    key = f.get("collection")
    if key is None or key == "":
        if t == "collection_list" and coll_names:
            errors.append("%s needs a collection: the model declares %s"
                          % (where, ", ".join(sorted(coll_names))))
        return
    if not isinstance(key, str) or not const.PAGE_KEY_RE.match(key):
        errors.append('%s.collection must match ^[a-z][a-z0-9-]{0,31}$ (got: %r)'
                      % (where, key))
    elif coll_names and key not in coll_names:
        errors.append("%s references an unknown collection %r (declared: %s)"
                      % (where, key, ", ".join(sorted(coll_names)) or "none"))
    sort = f.get("sort")
    if sort is not None and sort not in ("date", "title"):
        errors.append("%s.sort must be date|title (got: %r)" % (where, sort))
    layout = f.get("layout")
    if layout is not None and layout not in ("list", "grid"):
        errors.append("%s.layout must be list|grid (got: %r)" % (where, layout))
    limit = f.get("limit")
    if limit is not None and limit != "":
        try:
            n = int(limit)
        except (TypeError, ValueError):
            errors.append("%s.limit must be a whole number (got: %r)" % (where, limit))
        else:
            if not 0 <= n <= 200:
                errors.append("%s.limit must be 0-200 (got: %r)" % (where, limit))


def _validate_form(f, where, errors):
    """A form is only as good as its delivery settings: a bad mode, or an
    endpoint/mailto mode with nowhere to send, is rejected at POST time rather
    than shipping a <form> that silently drops every submission."""
    modes = const.FORM_MODES
    mode = f.get("mode")
    if mode is None:
        mode = "netlify"  # the default; the renderer clamps to it too
    if mode not in modes:
        errors.append('%s.mode must be %s (got: %r)' % (where, "|".join(modes), mode))
        return
    endpoint = f.get("endpoint")
    endpoint = endpoint.strip() if isinstance(endpoint, str) else ""
    if mode == "endpoint":
        if safe_url(endpoint) is None:
            errors.append('%s needs an http(s) endpoint URL when mode is "endpoint" '
                          '(got: %r)' % (where, f.get("endpoint")))
    elif mode == "mailto":
        if not endpoint or "@" not in endpoint or " " in endpoint:
            errors.append('%s needs an email address in "endpoint" when mode is '
                          '"mailto" (got: %r)' % (where, f.get("endpoint")))
    method = f.get("method")
    if method is not None and method not in const.FORM_METHODS:
        errors.append('%s.method must be %s (got: %r)'
                      % (where, "|".join(const.FORM_METHODS), method))
    rows = f.get("fields")
    if rows is not None:
        if not isinstance(rows, list):
            errors.append("%s.fields must be a list" % where)
        else:
            seen = set()
            for i, r in enumerate(rows):
                if not isinstance(r, dict):
                    errors.append("%s.fields[%d] must be an object" % (where, i + 1))
                    continue
                key = r.get("key")
                if not isinstance(key, str) or not const.FIELD_KEY_RE.match(key):
                    errors.append('%s.fields[%d].key must match ^[a-z][a-z0-9_-]{0,31}$ '
                                  '(got: %r)' % (where, i + 1, key))
                elif key in seen:
                    errors.append("duplicate form field key: %r" % key)
                else:
                    seen.add(key)


COLLECTION_KINDS = ("text", "richtext", "textarea", "asset", "strings", "date",
                    "bool", "number", "url")


def _validate_page_binding(p, where, coll_names, errors):
    """page["collection"] / page["template"]: the item-template binding. A page
    bound to a collection that does not exist would export nothing at all, so
    that is an error; "template" without a collection is pointless but not
    fatal (the page just exports as a normal page with unresolved refs)."""
    coll = p.get("collection")
    if coll is not None and coll != "":
        if not isinstance(coll, str) or not const.PAGE_KEY_RE.match(coll):
            errors.append('%s.collection must match ^[a-z][a-z0-9-]{0,31}$ (got: %r)'
                          % (where, coll))
        elif coll_names and coll not in coll_names:
            errors.append('%s references an unknown collection %r (declared: %s)'
                          % (where, coll, ", ".join(sorted(coll_names)) or "none"))
    tpl = p.get("template")
    if tpl is not None and not isinstance(tpl, bool):
        errors.append("%s.template must be true or false (got: %r)" % (where, tpl))


def _validate_collections(m, errors):
    """Validate model["collections"] and model["items"], and return the declared
    keys (so block-level validation can reject a reference to one that does not
    exist). Absent = tolerated: a site with no collections is the normal case."""
    from .. import collections as C
    colls = m.get("collections")
    if colls is None:
        colls = []
    if not isinstance(colls, list):
        errors.append("collections must be a list")
        return set()
    keys = set()
    for i, c in enumerate(colls):
        where = "collections[%d]" % i
        if not isinstance(c, dict):
            errors.append("%s must be an object" % where)
            continue
        key = c.get("key")
        if not isinstance(key, str) or not const.PAGE_KEY_RE.match(key):
            errors.append('%s.key must match ^[a-z][a-z0-9-]{0,31}$ (got: %r)'
                          % (where, key))
        elif key in keys:
            errors.append("duplicate collection key: %s" % key)
        else:
            keys.add(key)
        fields = c.get("fields")
        if fields is not None:
            if not isinstance(fields, list):
                errors.append("%s.fields must be a list" % where)
            else:
                seen = set()
                for fi, f in enumerate(fields):
                    if not isinstance(f, dict):
                        errors.append("%s.fields[%d] must be an object" % (where, fi + 1))
                        continue
                    fk = f.get("key")
                    if not isinstance(fk, str) or not const.FIELD_KEY_RE.match(fk):
                        errors.append('%s.fields[%d].key must match '
                                      '^[a-z][a-z0-9_-]{0,31}$ (got: %r)'
                                      % (where, fi + 1, fk))
                    elif fk in seen:
                        errors.append("duplicate field key in collection %r: %s"
                                      % (key, fk))
                    else:
                        seen.add(fk)
                    kind = f.get("kind")
                    if kind is not None and kind not in COLLECTION_KINDS:
                        errors.append("%s.fields[%d].kind must be one of %s (got: %r)"
                                      % (where, fi + 1, "|".join(COLLECTION_KINDS), kind))
    # role fields must name a declared field, or the convention silently misses
    for c in colls:
        if not isinstance(c, dict):
            continue
        declared = {f.get("key") for f in C.fields_of(c)}
        for role in ("slug_field", "date_field", "draft_field"):
            name = c.get(role)
            if name is not None and name != "" and name not in declared:
                errors.append('collection %r: %s names a field that is not declared: %r'
                              % (c.get("key"), role, name))

    items = m.get("items")
    if items is not None:
        if not isinstance(items, dict):
            errors.append("items must be an object keyed by collection key")
        else:
            for key, rows in sorted(items.items()):
                if key not in keys:
                    errors.append("items[%r] has no matching collection" % key)
                if not isinstance(rows, list):
                    errors.append("items[%r] must be a list" % key)
                    continue
                seen = set()
                for ii, it in enumerate(rows):
                    where = "items[%s][%d]" % (key, ii + 1)
                    if not isinstance(it, dict):
                        errors.append("%s must be an object" % where)
                        continue
                    iid = it.get("id")
                    if iid is not None and (not isinstance(iid, str) or iid == ""):
                        errors.append("%s.id must be a non-empty string" % where)
                    elif iid is not None and iid in seen:
                        errors.append("duplicate item id in %r: %s" % (key, iid))
                    else:
                        seen.add(iid)
                    if "fields" in it and not isinstance(it["fields"], dict):
                        errors.append("%s.fields must be an object" % where)
    return keys


def validate_model(m):
    errors = []
    if not isinstance(m, dict):
        return ["root must be a JSON object"]
    asset_names = set(m.get("assets")) if isinstance(m.get("assets"), dict) else set()
    coll_names = _validate_collections(m, errors)

    th = m.get("theme")
    if not isinstance(th, dict):
        errors.append("theme must be an object")
    else:
        for k in ("accent", "background", "text", "font", "content_width"):
            if k not in th:
                errors.append("theme key missing: %s" % k)
        if "font" in th and th["font"] not in const.FONTS:
            errors.append("theme.font must be sans|serif|mono")
        if "content_width" in th:
            try:
                cw = int(th["content_width"])
                if not 480 <= cw <= 1100:
                    errors.append("theme.content_width must be 480-1100")
            except (TypeError, ValueError):
                errors.append("theme.content_width must be an int")

    pages = m.get("pages")
    if not isinstance(pages, list) or not pages:
        errors.append("pages must be a non-empty list")
    else:
        seen = set()
        for i, p in enumerate(pages):
            where = "pages[%d]" % i
            if not isinstance(p, dict):
                errors.append("%s must be an object" % where)
                continue
            key = p.get("key")
            if not isinstance(key, str) or not const.PAGE_KEY_RE.match(key):
                errors.append("%s.key must match ^[a-z][a-z0-9-]{0,31}$ (got: %r)" % (where, key))
            elif key in seen:
                errors.append("duplicate page key: %s" % key)
            else:
                seen.add(key)
            # slug goes into export relpaths (export_name -> do_export); a
            # hand-edited "../../x" would write outside export/. Same rule
            # the client enforces (ui/js/dom.js SLUG_RE); empty = use key.
            slug = p.get("slug")
            if slug not in (None, "") and (not isinstance(slug, str)
                                           or not const.SLUG_RE.match(slug)):
                errors.append("%s.slug must match ^[a-z][a-z0-9-]{0,31}$ or be empty (got: %r)"
                              % (where, slug))
            _validate_page_binding(p, where, coll_names, errors)
            if "blocks" in p and not isinstance(p["blocks"], list):
                errors.append("%s.blocks must be a list" % where)
            else:
                for bi, b in enumerate(p.get("blocks") or []):
                    bt = b.get("type") if isinstance(b, dict) else None
                    what = "button block" if bt in ("button", "image_button") else "block"
                    validate_block(b, "%s #%d in page \"%s\""
                                   % (what, bi + 1, p.get("key") or "?"), asset_names,
                                   errors, coll_names)
                _validate_blocks(p.get("blocks") or [], "page \"%s\"" % (p.get("key") or "?"),
                                 asset_names, errors, parent_type=None, depth=0,
                                 coll_names=coll_names)
            for field in ("header_override", "footer_override"):
                ov = p.get(field)
                if ov is not None:
                    if not isinstance(ov, dict):
                        errors.append("%s.%s must be null or an object" % (where, field))
                    elif not isinstance(ov.get("buttons", []), list):
                        errors.append("%s.%s.buttons must be a list" % (where, field))
                    else:
                        for bi, b in enumerate(ov["buttons"]):
                            validate_button(b, "%s override button #%d in page \"%s\""
                                            % (field.replace("_override", ""), bi + 1,
                                               p.get("key") or "?"), errors)

    for field in ("header", "footer"):
        obj = m.get(field)
        if obj is None:
            continue
        if not isinstance(obj, dict):
            errors.append("%s must be an object" % field)
        elif not isinstance(obj.get("buttons", []), list):
            errors.append("%s.buttons must be a list" % field)
        else:
            for bi, b in enumerate(obj.get("buttons") or []):
                validate_button(b, "%s button #%d" % (field, bi + 1), errors)

    # "designs": the UI-managed block catalogue. Absent/null = tolerated (back-compat).
    designs = m.get("designs")
    if designs is not None and not isinstance(designs, list):
        errors.append("designs must be a list")
    if isinstance(designs, list):
        for di, d in enumerate(designs):
            where = "designs[%d]" % di
            if not isinstance(d, dict):
                errors.append("%s must be an object" % where)
                continue
            name = d.get("name")
            if not isinstance(name, str) or name.strip() == "" or len(name) > 40:
                errors.append("%s.name must be a non-empty string of at most 40 characters (got: %r)"
                              % (where, name))
            bl = d.get("blocks")
            if bl is not None and not isinstance(bl, list):
                errors.append("%s.blocks must be a list" % where)
            else:
                for bi, b in enumerate(bl or []):
                    bt = b.get("type") if isinstance(b, dict) else None
                    what = "button block" if bt in ("button", "image_button") else "block"
                    validate_block(b, "%s #%d in design \"%s\""
                                   % (what, bi + 1, name if isinstance(name, str) else "?"),
                                   asset_names, errors)

    assets = m.get("assets", {})
    if not isinstance(assets, dict):
        errors.append("assets must be an object")
    else:
        for k in assets:
            if not isinstance(k, str) or not const.ASSET_KEY_RE.match(k) or k in (".", ".."):
                errors.append("asset key invalid: %r" % k)
    return errors