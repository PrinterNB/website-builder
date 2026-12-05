"""The block registry: type name -> BlockSpec, populated by wxb.blocks.

`wxb/blocks/*` self-registers on import; the first registry query lazily
imports them (import order can never leave the registry half-filled, and
there is no import cycle: registry -> blocks -> registry is resolved at call
time, not import time).
"""

from .spec import FIELD_KINDS, BlockSpec, FieldSpec  # noqa: F401

REGISTRY = {}
_LOADED = False


def register(spec):
    REGISTRY[spec.type] = spec
    return spec


def _ensure_loaded():
    global _LOADED
    if not _LOADED:
        _LOADED = True
        import wxb.blocks  # noqa: F401  (side effect: registers every type)


def get(type_name):
    _ensure_loaded()
    return REGISTRY.get(type_name)


def all_types():
    _ensure_loaded()
    return sorted(REGISTRY)


def reset():
    """Test hook: drop every registration."""
    global _LOADED
    REGISTRY.clear()
    _LOADED = False