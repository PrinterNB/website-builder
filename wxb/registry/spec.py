"""The block specification vocabulary: one source of truth for types, fields
and defaults. `registry/` stays independent of `blocks/` and `render/` so the
HTTP layer can serve the schema without dragging in renderer state."""

from dataclasses import dataclass
from typing import Any, Callable

FIELD_KINDS = frozenset({
    "text", "richtext", "textarea", "enum", "int", "number", "bool", "color",
    "slug", "url", "asset", "asset_list", "strings", "objects",
    "link", "raw_html", "raw_css", "json",
})


@dataclass(frozen=True)
class FieldSpec:
    key: str
    kind: str = "text"
    label: str = ""
    default: Any = None            # None means "kind's zero value"
    help: str = ""
    options: tuple = ()            # enum: ((value, label), ...)
    options_from: str = ""         # "pages" | "assets" | "collections" | "anchor_names"
    min: Any = None
    max: Any = None
    step: Any = None
    fields: tuple = ()             # objects: nested FieldSpecs per row
    group: str = "Content"         # inspector accordion bucket
    advanced: bool = False         # collapsed by default
    responsive: bool = False       # style field -> also writable per-breakpoint
    show_if: tuple = ()            # ((field, value), ...) -- all must hold
    required: bool = False
    md: bool = False               # run through md_to_html
    danger: bool = False           # raw_html/raw_css: red badge in inspector
    inline: bool = False           # this field is the contenteditable target
    max_items: int = 0


@dataclass(frozen=True)
class BlockSpec:
    type: str
    label: str
    icon: str                      # key into the client ICONS set
    group: str                     # Add-panel row: "Text", "Media", ...
    order: int = 100
    blurb: str = ""
    fields: tuple = ()
    render: Callable = None        # (node, ctx) -> str
    container: bool = False        # may hold children
    child_kinds: tuple = ()        # allowed child types; () = any
    max_children: int = 0
    nestable: bool = True          # False for section/column -- root/columns only
    tags: tuple = ()               # ("bleed",) drives editor affordances
    custom_inspector: str = ""     # escape hatch