"""`ref` bindings: the one piece of databinding this builder has (plan 10.8).

A block on an item-template page can point a prop at a collection field
instead of hard-coding text:

    {"id": "b_1", "type": "paragraph", "props": {"text": {"ref": "body"}}}
    {"id": "b_2", "type": "heading",   "props": {"text": {"ref": "title"}}}
    {"id": "b_3", "type": "custom_html", "ref": {"field": "body"}}   <- node level

`resolve_refs` substitutes the item's value BEFORE the renderer runs, so the
value goes through exactly the escaping the field it lands in would have used
anyway: a paragraph's text is escaped, a custom_html block's is verbatim (that
is what custom_html IS). Nothing here escapes twice and nothing here bypasses
the renderers.
"""

from .. import collections as C

# Node-level binding: {"ref": {"field": "body"}} names the field; the prop it
# lands in depends on the block (custom_html takes html, everything else text).
_NODE_REF_PROP = {"custom_html": "html"}
_DEFAULT_NODE_REF_PROP = "text"


def is_ref(value):
    """True for a {"ref": "<field name>"} prop value."""
    return isinstance(value, dict) and isinstance(value.get("ref"), str)


def _node_ref_prop(node):
    t = node.get("type") if isinstance(node, dict) else None
    return _NODE_REF_PROP.get(t, _DEFAULT_NODE_REF_PROP)


def resolve_refs(node, item):
    """`node` with every ref substituted from `item`.

    Returns the node itself when there is nothing to substitute (the common
    case: most blocks are not bound), and a shallow copy otherwise -- the
    caller's model is never mutated, because the store hands out a cached
    model shared between requests.

    Two shapes are understood:
      prop level   props.<key> == {"ref": "field"}
      node level   node["ref"] == {"field": "body"}  -> the block's main prop
    An unresolvable ref becomes "" rather than a chip: a template rendered
    against an item that lacks the field should look empty, not broken."""
    if not isinstance(node, dict) or not isinstance(item, dict):
        return node
    fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
    props = node.get("props")
    if not isinstance(props, dict):
        props = {}

    out_props = None
    for key, value in props.items():
        if is_ref(value):
            if out_props is None:
                out_props = dict(props)
            out_props[key] = C.coerce(fields.get(value["ref"]))

    node_ref = node.get("ref")
    if isinstance(node_ref, dict) and isinstance(node_ref.get("field"), str):
        prop = _node_ref_prop(node)
        current = (out_props if out_props is not None else props).get(prop)
        if not is_ref(current):  # an explicit prop-level ref wins
            if out_props is None:
                out_props = dict(props)
            out_props[prop] = C.coerce(fields.get(node_ref["field"]))

    if out_props is None and node_ref is None:
        return node
    out = dict(node)
    if out_props is not None:
        out["props"] = out_props
    return out


def has_refs(node):
    """Cheap pre-check: does this node tree carry any binding at all? Used to
    skip the copy for the (usual) unbound block."""
    if not isinstance(node, dict):
        return False
    if isinstance(node.get("ref"), dict):
        return True
    props = node.get("props")
    if not isinstance(props, dict):
        return False
    for value in props.values():
        if _walk(value, 0):
            return True
    return False


def _walk(value, depth):
    if depth > 6:
        return False
    if is_ref(value):
        return True
    if isinstance(value, dict):
        return any(_walk(v, depth + 1) for v in value.values())
    if isinstance(value, list):
        return any(_walk(v, depth + 1) for v in value)
    return False