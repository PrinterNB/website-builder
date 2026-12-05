"""Edit-mode canvas markup. The ONLY module that knows the editor exists.

wrap() adds a layout-transparent wrapper around every block when (and only
when) ctx.edit is set: .wb{position:relative} and nothing else, so margins,
full-bleed strips and the reading column are untouched, and gen_css contains
zero child combinators, so no rule can be broken by an extra level.

Export always renders with edit=False -- and the preview route forces
edit=False when base=export -- so none of this can reach exported bytes
(test_parity asserts exactly that).
"""

from ..text import esc


def wrap(node, html, ctx):
    if not ctx.edit:
        return html
    nid = node.get("id") if isinstance(node, dict) else None
    ntype = node.get("type") if isinstance(node, dict) else None
    return '<div class="wb" data-wb="%s" data-wb-type="%s">%s</div>' % (
        esc(nid or ""), esc(ntype or ""), html)


def editable_attrs(field_key, ctx):
    """contenteditable attributes for a field that the canvas may edit inline.
    Phase 2 keys this off the runtime's inline-table; FieldSpec.inline takes
    over in Phase 3."""
    if not ctx.edit or not field_key:
        return ""
    return ' contenteditable="true" spellcheck="false" data-wb-field="%s"' % esc(field_key)