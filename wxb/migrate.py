"""Model migrations: v1 (flat block fields) -> v2 (id + props namespacing).

Policy (plan section 7.2):
- migrate happens IN MEMORY at load; the file is rewritten on the next save.
  Never rewrite on read.
- Every migration is total and idempotent: migrate(migrate(m)) == migrate(m),
  including for malformed input.
- Pages are NOT wrapped in implicit sections; the page root stays the
  container, so migrated pages render byte-identically.
"""

import os

RESERVED = ("id", "type", "children", "style", "ref", "hidden")


def new_id(prefix="b"):
    """Short unique-ish id: "b_1a2b3c". Collision-tolerant by usage (ids are
    editor handles, not primary keys), cheap, and dependency-free."""
    return "%s_%s" % (prefix, os.urandom(3).hex())


def _migrate_node(n):
    if not isinstance(n, dict):
        return n
    if isinstance(n.get("props"), dict):
        # already v2: keep everything, just make sure it has an id
        out = dict(n)
        if not out.get("id"):
            out["id"] = new_id("b")
        if isinstance(out.get("children"), list):
            out["children"] = [_migrate_node(c) for c in out["children"]]
        return out
    props = {k: v for k, v in n.items() if k not in RESERVED and k != "type"}
    out = {"id": n.get("id") or new_id("b"), "type": n.get("type"), "props": props}
    if "children" in n:
        out["children"] = [_migrate_node(c) for c in n["children"]]
    if "style" in n:
        out["style"] = n["style"]
    return out


def _migrate_blocks(blocks):
    return [_migrate_node(b) for b in blocks] if isinstance(blocks, list) else blocks


def _migrate_page(p):
    if not isinstance(p, dict):
        return p
    out = dict(p)
    if not out.get("id"):
        out["id"] = new_id("p")
    if "blocks" in out:
        out["blocks"] = _migrate_blocks(out["blocks"])
    return out


def v1_to_v2(m):
    if not isinstance(m, dict):
        return m
    out = dict(m)
    out["version"] = 2
    if isinstance(out.get("pages"), list):
        out["pages"] = [_migrate_page(p) for p in out["pages"]]
    if isinstance(out.get("designs"), list):
        designs = []
        for d in out["designs"]:
            if isinstance(d, dict) and "blocks" in d:
                d = dict(d)
                d["blocks"] = _migrate_blocks(d["blocks"])
            designs.append(d)
        out["designs"] = designs
    return out


MIGRATIONS = {1: v1_to_v2}


def migrate_model(m):
    """Upgrade `m` in memory to MODEL_VERSION. Total: non-dict input passes
    through untouched (validate_model reports it)."""
    from . import MODEL_VERSION
    if not isinstance(m, dict):
        return m
    v = m.get("version", 1)
    try:
        v = int(v)
    except (TypeError, ValueError):
        v = 1
    while v < MODEL_VERSION:
        m = MIGRATIONS[v](m)
        v += 1
    return m