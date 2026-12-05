"""Structural container types: section, container, columns, column.

The page root stays the default container (today's main.content) -- nesting
appears only when the user adds one of these. Renderers call
ctx.render_children(node); the dispatcher never learns about nesting.
"""

from html import escape as html_escape

from .. import const, text as T
from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of
from ..render.css import css_color, hex_ok

_ALIGN = (("left", "Left"), ("center", "Centre"), ("right", "Right"))
_VERTICAL = (("top", "Top"), ("middle", "Middle"), ("bottom", "Bottom"))
_WIDTHS = (("small", "Narrow"), ("medium", "Medium"), ("wide", "Wide"), ("full", "Full width"))


def _align_cls(p, prefix="wb-con-align-"):
    a = p.get("align")
    return (" " + prefix + a) if a in ("left", "center", "right") else ""


def r_section(node, ctx):
    """Full-width band with an optional background colour and anchor target."""
    p = props_of(node)
    attrs = ' class="wb-section"'
    bg = p.get("bg")
    if isinstance(bg, str) and hex_ok(bg):
        attrs += ' style="background:%s"' % html_escape(css_color(bg, "accent"), quote=True)
    ahead = ""
    name = p.get("anchor")
    if isinstance(name, str) and const.PAGE_KEY_RE.match(name):
        ahead = '<a class="wb-anchor-target" id="%s"></a>' % html_escape(name, quote=True)
    return "<section%s>%s%s</section>" % (attrs, ahead, ctx.render_children(node))


def r_container(node, ctx):
    """Max-width box inside a section."""
    p = props_of(node)
    width = p.get("width")
    if width not in ("small", "medium", "wide", "full"):
        width = "medium"
    return '<div class="wb-container wb-container-%s%s">%s</div>' % (
        width, _align_cls(p), ctx.render_children(node))


def r_columns(node, ctx):
    """Grid of column nodes only (child_kinds pins that)."""
    p = props_of(node)
    cols = p.get("columns", 3)
    try:
        cols = int(cols)
    except (TypeError, ValueError):
        cols = 3
    cols = max(2, min(4, cols))
    gap = p.get("gap", 12)
    try:
        gap = max(0, min(48, int(gap)))
    except (TypeError, ValueError):
        gap = 12
    stack = " wb-cols-stack" if p.get("responsive_stack") is not False else ""
    return '<div class="wb-columns wb-columns-%d%s" style="gap:%dpx">%s</div>' % (
        cols, stack, gap, ctx.render_children(node))


def r_column(node, ctx):
    p = props_of(node)
    grow = p.get("grow", 1)
    try:
        grow = max(1, min(12, int(grow)))
    except (TypeError, ValueError):
        grow = 1
    v = p.get("vertical")
    vcls = (" wb-col-align-" + v) if v in ("top", "middle", "bottom") else ""
    return '<div class="wb-column%s" style="flex:%d">%s</div>' % (
        vcls + _align_cls(p, "wb-col-text-"), grow, ctx.render_children(node))


register(BlockSpec(type="section", label="Section", icon="design", group="Sections", order=10,
                   blurb="Full-width band with its own background", render=r_section,
                   container=True, nestable=False, tags=("bleed",),
                   fields=(
                       FieldSpec("bg", "color", "Background colour", default=None, group="Style"),
                       FieldSpec("anchor", "slug", "Anchor name", default=None,
                                 help="Buttons and menu links can jump here", group="Style"),
                   )))
register(BlockSpec(type="container", label="Container", icon="welcome", group="Sections", order=20,
                   blurb="Centered box that constrains the content width", render=r_container,
                   container=True,
                   fields=(
                       FieldSpec("width", "enum", "Width", default="medium", group="Style",
                                 options=_WIDTHS),
                       FieldSpec("align", "enum", "Alignment", default=None, group="Style",
                                 options=_ALIGN),
                   )))
register(BlockSpec(type="columns", label="Columns", icon="features", group="Sections", order=30,
                   blurb="A row of columns", render=r_columns,
                   container=True, child_kinds=("column",),
                   fields=(
                       FieldSpec("columns", "enum", "Column count", default=3,
                                 options=((2, "2"), (3, "3"), (4, "4"))),
                       FieldSpec("gap", "int", "Gap (px)", default=12, min=0, max=48),
                       FieldSpec("responsive_stack", "bool", "Stack on phones", default=True),
                   )))
register(BlockSpec(type="column", label="Column", icon="pricing", group="Sections", order=40,
                   blurb="One column of a Columns block", render=r_column,
                   container=True, nestable=False,
                   fields=(
                       FieldSpec("grow", "int", "Grow", default=1, min=1, max=12),
                       FieldSpec("vertical", "enum", "Vertical alignment", default=None,
                                 group="Style", options=_VERTICAL),
                       FieldSpec("align", "enum", "Text alignment", default=None, group="Style",
                                 options=_ALIGN),
                   )))