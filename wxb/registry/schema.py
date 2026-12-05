"""build_schema(): the GET /api/schema payload. Deterministic and
byte-stable across calls (the client caches it; nondeterminism would thrash
that cache)."""

import json

from .. import MODEL_VERSION
from . import REGISTRY, _ensure_loaded


def _field_dict(f):
    return {
        "key": f.key, "kind": f.kind, "label": f.label, "default": f.default,
        "help": f.help, "options": [list(o) for o in f.options],
        "options_from": f.options_from, "min": f.min, "max": f.max, "step": f.step,
        "fields": [_field_dict(sub) for sub in f.fields],
        "group": f.group, "advanced": f.advanced, "responsive": f.responsive,
        "show_if": [list(c) for c in f.show_if], "required": f.required,
        "md": f.md, "danger": f.danger, "inline": f.inline, "max_items": f.max_items,
    }


def build_schema():
    _ensure_loaded()
    from ..templates import library
    types = []
    for t in sorted(REGISTRY):
        s = REGISTRY[t]
        types.append({
            "type": s.type,
            "label": s.label,
            "icon": s.icon,
            "group": s.group,
            "order": s.order,
            "blurb": s.blurb,
            "fields": [_field_dict(f) for f in s.fields],
            "container": s.container,
            "child_kinds": list(s.child_kinds),
            "max_children": s.max_children,
            "nestable": s.nestable,
            "tags": list(s.tags),
            "custom_inspector": s.custom_inspector,
        })
    return {"model_version": MODEL_VERSION, "types": types,
            "presets": library.PRESETS,
            "templates": library.FULL_PAGE_TEMPLATES,
            "theme_presets": library.THEME_PRESETS,
            "swatches": library.SWATCHES}


def schema_json():
    return json.dumps(build_schema(), sort_keys=False, ensure_ascii=False)