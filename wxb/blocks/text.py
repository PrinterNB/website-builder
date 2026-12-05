"""Text block types: heading, paragraph, quote, list."""

from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of
from .. import text as T

_ALIGN = (("left", "Left"), ("center", "Centre"), ("right", "Right"))

_md, esc = T._md, T.esc


_ALIGN_OK = ("left", "center", "right")


def _align_attr(p):
    """Empty unless a whitelisted align is set: blocks without it render
    byte-identically to the pre-Phase-3 output."""
    a = p.get("align")
    return (" align-" + a) if a in _ALIGN_OK else ""


def _class_attr(node, *extras):
    """class="..." assembled from align + per-breakpoint override classes;
    empty string when there is nothing to say (bytes stay untouched)."""
    from ..render.blocks import style_override_classes
    parts = [e.strip() for e in extras if e and e.strip()]
    ov = style_override_classes(node)
    if ov:
        parts.append(ov)
    return (' class="%s"' % " ".join(parts)) if parts else ""


def r_heading(node, ctx):
    p = props_of(node)
    level = p.get("level", 2)
    if level not in (1, 2, 3):
        level = 2
    return "<h%d%s>%s</h%d>" % (
        level, _class_attr(node, _align_attr(p)),
        _md(esc(p.get("text", "")), ctx.model, ctx.base), level)


def r_paragraph(node, ctx):
    p = props_of(node)
    return "<p%s>%s</p>" % (
        _class_attr(node, _align_attr(p)),
        _md(esc(p.get("text", "")), ctx.model, ctx.base))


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
                   blurb="A title or section heading", render=r_heading,
                   fields=(
                       FieldSpec("text", "richtext", "Heading", default="New heading",
                                 inline=True, required=True, md=True),
                       FieldSpec("level", "enum", "Size", default=2,
                                 options=((1, "H1 — biggest"), (2, "H2"), (3, "H3"))),
                       FieldSpec("align", "enum", "Alignment", default=None, group="Style",
                                 options=_ALIGN, responsive=True),
                   )))
register(BlockSpec(type="paragraph", label="Paragraph", icon="paragraph", group="Text", order=20,
                   blurb="Body text with markdown-lite formatting", render=r_paragraph,
                   fields=(
                       FieldSpec("text", "richtext", "Text",
                                 default="New paragraph. Supports **bold**, *italic*, "
                                         "[a link](to:__firstPageKey) and [ext](https://example.com).",
                                 help="markdown-lite: **bold** *italic* [label](to:key) [label](https://url)",
                                 inline=True, required=True, md=True),
                       FieldSpec("align", "enum", "Alignment", default=None, group="Style",
                                 options=_ALIGN, responsive=True),
                   )))
register(BlockSpec(type="quote", label="Quote", icon="quote", group="Decorative", order=20,
                   blurb="A quoted passage with attribution", render=r_quote,
                   fields=(
                       FieldSpec("text", "richtext", "Quote", default="A thought worth quoting.",
                                 inline=True, required=True, md=True),
                       FieldSpec("attribution", "text", "Attribution", default="Someone", md=True),
                   )))
register(BlockSpec(type="list", label="List", icon="list", group="Interactive", order=10,
                   blurb="Bulleted or numbered list", render=r_list,
                   fields=(
                       FieldSpec("items", "strings", "Items", required=True, max_items=50,
                                 default=["First", "Second", "Third"]),
                       FieldSpec("ordered", "bool", "Numbered list", default=False),
                   )))