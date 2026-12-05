"""RenderCtx: request-scoped render parameters.

Deliberately tiny in Phase 1: model + base. The edit flag, url_style and CMS
item land here in Phases 2/5 -- renderers already receive ctx, never raw
globals, so those additions touch one constructor.
"""

from .. import text


class RenderCtx:
    def __init__(self, model, base):
        self.model = model if isinstance(model, dict) else {}
        self.base = base

    def page_keys(self):
        return text.page_keys(self.model)