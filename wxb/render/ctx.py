"""RenderCtx: request-scoped render parameters.

Deliberately tiny: model + base + edit, plus the CMS item (Phase 5). Renderers
receive ctx, never raw globals, so adding a parameter touches one constructor.

`item` is a collection item -- {"id": ..., "fields": {...}} -- set only when
rendering an item-template page. `collection` is the collection it belongs to,
so a `collection_item` block can read its conventions without a lookup.
"""

from .. import text

MAX_DEPTH = 12


class RenderCtx:
    def __init__(self, model, base, edit=False, item=None, collection=None,
                 doc_path=None):
        self.model = model if isinstance(model, dict) else {}
        self.base = base
        self.edit = bool(edit)
        self.depth = 0
        # Where THIS document lands in the export ("posts/hello/index.html").
        # A collection_list needs it to link to sibling item pages with the
        # right number of "../". None -> the page's own export name.
        self.doc_path = doc_path
        # The CMS item this document is rendering, or None for an ordinary page.
        self.item = item if isinstance(item, dict) else None
        self.collection = collection if isinstance(collection, dict) else None

    @property
    def in_item(self):
        """True while rendering a collection item template."""
        return self.item is not None

    def page_keys(self):
        return text.page_keys(self.model)

    def render_children(self, node):
        """Recursive child rendering for container blocks. MAX_DEPTH is
        enforced here AND in the validator so a hand-corrupted file cannot
        cause a RecursionError."""
        from .blocks import render_node
        kids = node.get("children") if isinstance(node, dict) else None
        if not isinstance(kids, list) or not kids:
            return ""
        if self.depth >= MAX_DEPTH:
            return text.chip("max nesting depth reached")
        out = []
        for k in kids:
            self.depth += 1
            try:
                out.append(render_node(k, self))
            finally:
                self.depth -= 1
        return "".join(out)