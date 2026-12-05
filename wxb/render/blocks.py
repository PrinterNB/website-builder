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
        href = text.anchored_href(key, base, anchor)
    elif b.get("url") is not None:
        href = safe_url(b.get("url"))
        if href is None:
            return label  # unsafe URL: label as plain text, no link
    else:
        return chip("Broken link: (no target)")
    return '<a class="btn %s" href="%s"%s>%s</a>' % (style, html_escape(href, quote=True), extra, label)


def render_node(node, ctx):
    """Dispatch one v2 node through its registry spec. Unknown/broken types
    render as visible chips, never crash (renderer invariant)."""
    if not isinstance(node, dict):
        return chip("unknown block")
    t = node.get("type")
    spec = get(t)
    fn = spec.render if spec is not None else None
    if fn is None:
        return chip("unknown block: %s" % t)
    try:
        return fn(node, ctx)
    except Exception:  # renderer invariant: visible placeholder, never a crash
        return chip("block failed: %s" % t)


def render_block(b, model, base):
    """Compatibility wrapper: render one block given (model, base) directly."""
    from .ctx import RenderCtx
    return render_node(b, RenderCtx(model, base))