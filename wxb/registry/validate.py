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


def _validate_children(node, t, where, asset_names, errors, parent_type, depth):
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
    _validate_blocks(kids, where, asset_names, errors, parent_type=t, depth=depth + 1)


def _validate_blocks(blocks, where, asset_names, errors, parent_type=None, depth=0):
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
            _validate_children(b, t, bwhere, asset_names, errors, t, depth)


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


def validate_block(b, where, asset_names, errors):
    """Per-block validation shared by page blocks and design blocks. Strict
    where the schema pins a value (a bad value is rejected at POST time);
    lenient elsewhere because the renderers chip/clamp anyway -- hand-edited
    project.json must still never crash."""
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
    # unknown block types stay unvalidated on purpose: they render as visible chips


def validate_model(m):
    errors = []
    if not isinstance(m, dict):
        return ["root must be a JSON object"]
    asset_names = set(m.get("assets")) if isinstance(m.get("assets"), dict) else set()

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
            if "blocks" in p and not isinstance(p["blocks"], list):
                errors.append("%s.blocks must be a list" % where)
            else:
                for bi, b in enumerate(p.get("blocks") or []):
                    bt = b.get("type") if isinstance(b, dict) else None
                    what = "button block" if bt in ("button", "image_button") else "block"
                    validate_block(b, "%s #%d in page \"%s\""
                                   % (what, bi + 1, p.get("key") or "?"), asset_names, errors)
                _validate_blocks(p.get("blocks") or [], "page \"%s\"" % (p.get("key") or "?"),
                                 asset_names, errors, parent_type=None, depth=0)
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