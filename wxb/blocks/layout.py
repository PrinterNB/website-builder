"""Layout block types: strip, box, divider."""

from html import escape as html_escape

from .. import text as T
from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of
from ..render.css import css_color, hex_ok, rgba_of, strip_tint, theme_colors

_md, esc = T._md, T.esc


def r_divider(node, ctx):
    return "<hr>"


def r_strip(node, ctx):
    """Full-bleed band. The escape past the content column is pure CSS
    (.strip{width:100vw;margin-left:calc(50% - 50vw)}). bg: hex via css_color;
    missing/invalid -> a light tint of the theme accent (mixed with the page bg)."""
    p = props_of(node)
    color = css_color(p.get("bg"), "accent") if hex_ok(p.get("bg")) else strip_tint(ctx.model)
    height = p.get("height") or "medium"
    if height not in ("low", "medium", "tall"):
        height = "medium"
    align = p.get("align") or "center"
    if align not in ("left", "center", "right"):
        align = "center"
    from ..render.blocks import style_override_classes
    extra = style_override_classes(node)
    cls = "strip strip-%s align-%s%s" % (height, align, (" " + extra) if extra else "")
    return ('<div class="%s" style="background:%s">%s</div>'
            % (cls, html_escape(color, quote=True), _md(esc(p.get("text", "")), ctx.model, ctx.base)))


def r_box(node, ctx):
    """Padded rounded panel. outline: 1.5px accent border, transparent bg;
    filled: accent bg + theme text color; soft: accent at ~12% opacity (inline
    rgba so it tracks whatever accent the theme carries)."""
    p = props_of(node)
    variant = p.get("variant") or "outline"
    if variant not in ("outline", "filled", "soft"):
        variant = "outline"
    style = ""
    if variant == "soft":
        accent, _page_bg = theme_colors(ctx.model)
        style = ' style="background:%s"' % html_escape(rgba_of(accent, 0.12), quote=True)
    out = ['<div class="box-panel box-%s"%s>' % (variant, style)]
    title = p.get("title")
    if title:
        out.append('<div class="box-title">%s</div>' % _md(esc(title), ctx.model, ctx.base))
    lines = p.get("lines")
    if isinstance(lines, list):
        for ln in lines:
            out.append('<p class="box-line">%s</p>' % _md(esc(ln), ctx.model, ctx.base))
    out.append("</div>")
    return "".join(out)


_ALIGN = (("left", "Left"), ("center", "Centre"), ("right", "Right"))

register(BlockSpec(type="divider", label="Divider", icon="divider", group="Decorative", order=10,
                   blurb="A horizontal rule", render=r_divider, tags=("bleed",)))
register(BlockSpec(type="strip", label="Strip", icon="strip", group="Strip", order=10,
                   blurb="Full-bleed colored band", render=r_strip, tags=("bleed",),
                   fields=(
                       FieldSpec("text", "richtext", "Text", default="New strip — click here",
                                 inline=True, md=True),
                       FieldSpec("bg", "color", "Background", default=None, group="Style",
                                 help="Hex colour; empty = a tint of the accent"),
                       FieldSpec("align", "enum", "Alignment", default="center", group="Style",
                                 options=_ALIGN, responsive=True),
                       FieldSpec("height", "enum", "Height", default="medium", group="Style",
                                 options=(("low", "Low"), ("medium", "Medium"), ("tall", "Tall"))),
                   )))
register(BlockSpec(type="box", label="Box", icon="box", group="Decorative", order=30,
                   blurb="A padded callout panel", render=r_box,
                   fields=(
                       FieldSpec("title", "text", "Title", default="Note", md=True),
                       FieldSpec("lines", "strings", "Lines", default=["First line", "Second line"]),
                       FieldSpec("variant", "enum", "Style", default="outline", group="Style",
                                 options=(("outline", "Outline"), ("filled", "Filled"),
                                          ("soft", "Soft tint"))),
                   )))