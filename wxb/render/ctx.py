"""RenderCtx: request-scoped render parameters.

Deliberately tiny in Phase 1: model + base. The edit flag, url_style and CMS
item land here in Phases 2/5 -- renderers already receive ctx, never raw
globals, so those additions touch one constructor.
"""

from .. import text

MAX_DEPTH = 12


class RenderCtx:
    def __init__(self, model, base, edit=False):
        self.model = model if isinstance(model, dict) else {}
        self.base = base
        self.edit = bool(edit)
        self.depth = 0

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