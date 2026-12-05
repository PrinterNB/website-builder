"""Text block types: heading, paragraph, quote, list."""

from ..registry import register, BlockSpec
from ..render.blocks import props_of
from .. import text as T

_md, esc = T._md, T.esc


def r_heading(node, ctx):
    p = props_of(node)
    level = p.get("level", 2)
    if level not in (1, 2, 3):
        level = 2
    return "<h%d>%s</h%d>" % (level, _md(esc(p.get("text", "")), ctx.model, ctx.base), level)


def r_paragraph(node, ctx):
    p = props_of(node)
    return "<p>%s</p>" % _md(esc(p.get("text", "")), ctx.model, ctx.base)


def r_quote(node, ctx):
    p = props_of(node)
    out = ["<blockquote>", "<p>%s</p>" % _md(esc(p.get("text", "")), ctx.model, ctx.base)]
    attr = p.get("attribution")
    if attr:
        out.append('<footer class="attribution">%s</footer>' % _md(esc(attr), ctx.model, ctx.base))
    out.append("</blockquote>")
    return "".join(out)


def r_list(node, ctx):
    p = props_of(node)
    items = p.get("items")
    if not isinstance(items, list):
        return T.chip("bad list: items must be a list")
    ordered = p.get("ordered") is True
    tag = "ol" if ordered else "ul"
    cls = "list-ordered" if ordered else "list-plain"
    return '<%s class="%s">%s</%s>' % (tag, cls,
                                       "".join("<li>%s</li>" % _md(esc(i), ctx.model, ctx.base) for i in items), tag)


register(BlockSpec(type="heading", label="Heading", icon="heading", group="Text", order=10,
                   blurb="A title or section heading", render=r_heading))
register(BlockSpec(type="paragraph", label="Paragraph", icon="paragraph", group="Text", order=20,
                   blurb="Body text with markdown-lite formatting", render=r_paragraph))
register(BlockSpec(type="quote", label="Quote", icon="quote", group="Decorative", order=20,
                   blurb="A quoted passage with attribution", render=r_quote))
register(BlockSpec(type="list", label="List", icon="list", group="Interactive", order=10,
                   blurb="Bulleted or numbered list", render=r_list))