"""Action block types: button, anchor."""

from html import escape as html_escape

from .. import text as T
from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of, button_html


def r_button_block(node, ctx):
    return button_html(props_of(node), ctx)


def r_anchor(node, ctx):
    """Invisible in-page marker; name must be a page-key-shaped slug."""
    from .. import const
    p = props_of(node)
    name = p.get("name")
    if not isinstance(name, str) or not const.PAGE_KEY_RE.match(name):
        return T.chip("bad anchor: %r" % name)
    return '<a id="%s"></a>' % html_escape(name, quote=True)


register(BlockSpec(type="button", label="Button", icon="button", group="Button", order=10,
                   blurb="A link styled as a button", render=r_button_block,
                   fields=(
                       FieldSpec("label", "text", "Label", default="Open", required=True),
                       FieldSpec("link", "link", "Link target", options_from="pages",
                                 required=True),
                       FieldSpec("style", "enum", "Style", default="pill", group="Style",
                                 options=(("pill", "Pill"), ("box", "Box"))),
                   )))
register(BlockSpec(type="anchor", label="Anchor", icon="anchor", group="Interactive", order=20,
                   blurb="An in-page jump target", render=r_anchor,
                   fields=(
                       FieldSpec("name", "slug", "Anchor name", required=True,
                                 help="Buttons and links can jump here"),
                   )))