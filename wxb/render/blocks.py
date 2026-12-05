"""Block dispatch + the shared button renderer.

The type -> renderer table itself lives in the block registry (wxb/registry):
every BlockSpec carries render=. This module owns only the dispatch loop, the
props view helper, and button_html -- shared by button blocks AND the
site header/footer buttons (which are flat dicts, never nodes).
"""

from html import escape as html_escape

from .. import text
from ..registry import get

esc = text.esc
chip = text.chip
safe_url = text.safe_url


def props_of(node):
    """The mapping a v2 node's fields live in ({} for malformed nodes)."""
    p = node.get("props") if isinstance(node, dict) else None
    return p if isinstance(p, dict) else {}


import re as _re

_OVERRIDE_ID_RE = _re.compile(r"\A[A-Za-z0-9_-]+\Z")
_OVERRIDE_ALIGNS = ("left", "center", "right")


def style_override_classes(node):
    """Generated class names for per-breakpoint style overrides (plan 7.4):
    node.style = {"mobile": {"align": ...}, "tablet": {...}} becomes
    wb-<id>__mobile-align-center etc. Values are whitelisted -- nothing from
    the model reaches the CSS except through these fixed shapes."""
    if not isinstance(node, dict):
        return ""
    style = node.get("style")
    nid = node.get("id")
    if not isinstance(style, dict) or not isinstance(nid, str) or not _OVERRIDE_ID_RE.match(nid):
        return ""
    out = []
    for bp in ("tablet", "mobile"):
        ov = style.get(bp)
        if not isinstance(ov, dict):
            continue
        a = ov.get("align")
        if a in _OVERRIDE_ALIGNS:
            out.append("wb-%s__%s-align-%s" % (nid, bp, a))
    return " ".join(out)


def anchor_ok(value):
    """Optional "anchor" on a button: a page-key-shaped slug, else ignored."""
    from .. import const
    return isinstance(value, str) and bool(const.PAGE_KEY_RE.match(value))


def button_html(b, ctx):
    """Renders one button from a FLAT mapping: a v2 button node's props, or a
    header/footer button dict (those are never nodes)."""
    model, base = ctx.model, ctx.base
    label = text._md(esc(b.get("label", "")), model, base)
    style = b.get("style", "pill")
    if style not in ("pill", "box"):
        style = "pill"
    extra = ' target="_blank" rel="noopener noreferrer"' if b.get("newtab") else ""
    if b.get("to") is not None:
        key = str(b.get("to"))
        if key not in ctx.page_keys():
            return chip("Broken link: %s" % key)
        anchor = b.get("anchor") if anchor_ok(b.get("anchor")) else None
        href = text.anchored_href(key, base, anchor, model)
    elif b.get("url") is not None:
        href = safe_url(b.get("url"))
        if href is None:
            return label  # unsafe URL: label as plain text, no link
    else:
        return chip("Broken link: (no target)")
    return '<a class="btn %s" href="%s"%s>%s</a>' % (style, html_escape(href, quote=True), extra, label)


def render_node(node, ctx):
    """Dispatch one v2 node through its registry spec. Unknown/broken types
    render as visible chips, never crash (renderer invariant).

    On an item-template page (ctx.item set) every `ref` binding is substituted
    first -- see render/refs.py. The substitution happens here, once, so no
    renderer has to know about collections."""
    if not isinstance(node, dict):
        return chip("unknown block")
    if getattr(ctx, "item", None) is not None:
        from .refs import has_refs, resolve_refs
        if has_refs(node):
            node = resolve_refs(node, ctx.item)
    t = node.get("type")
    spec = get(t)
    fn = spec.render if spec is not None else None
    if fn is None:
        return chip("unknown block: %s" % t)
    try:
        inner = fn(node, ctx)
    except Exception:  # renderer invariant: visible placeholder, never a crash
        return chip("block failed: %s" % t)
    if ctx.edit:
        from . import overlay
        inner = overlay.wrap(node, inner, ctx)
    return inner


def render_block(b, model, base):
    """Compatibility wrapper: render one block given (model, base) directly."""
    from .ctx import RenderCtx
    return render_node(b, RenderCtx(model, base))