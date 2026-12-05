"""Block type definitions. Importing this package registers every type with
the registry (idempotently -- the registry also lazy-imports it on first use).

Each module calls register(BlockSpec(...)) with render= pointing at its
(node, ctx) -> str renderer. Phase 1 moves the renderers here verbatim from
the pre-split builder; fields=() everywhere -- FieldSpecs land in Phase 3.
"""

from . import text, media, layout, action, connect, embed, structure  # noqa: F401
from . import form  # noqa: F401  (Phase 5: the static <form> block)
from . import collections  # noqa: F401  (Phase 5: collection_list/item)