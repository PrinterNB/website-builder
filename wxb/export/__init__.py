"""The export pipeline: one rendered set, written to disk or zipped.

The SEO side outputs (robots.txt / sitemap.xml / 404.html) live in .seo and
are appended by build_export_map, so POST /api/export and the zip share them.
"""

import io
import os
import shutil
import zipfile

from wxb import collections as C
from wxb import const, paths, text
from wxb.render.page import render_page
from wxb.render.css import gen_css
from wxb.export.collections import collection_files
from wxb.export.seo import seo_files

asset_on_disk = text.asset_on_disk


def build_export_map(model):
    """[(relative name, bytes)] -- THE RENDERED SET. One renderer for both
    destinations: POST /api/export writes exactly these, GET /api/export/zip zips
    exactly these.

    Item-template pages are NOT written as themselves: the collection fan-out
    turns each one into a document per published item (see
    wxb/export/collections.py). A model with no collections produces exactly
    the same list it always did."""
    out = []
    for p in model.get("pages", []):
        if not isinstance(p, dict):
            continue
        if C.is_template_page(p):
            continue
        key = str(p.get("key") or "")
        if not const.PAGE_KEY_RE.match(key):
            continue
        fname = text.export_name(model, key)
        out.append((fname, render_page(model, key, "").encode("utf-8")))
    out.append(("style.css", gen_css(model).encode("utf-8")))
    for name in sorted(referenced_assets(model)):
        if asset_on_disk(name):
            out.append(("assets/" + name, (paths.ASSETS_DIR / name).read_bytes()))
    out.extend(collection_files(model))
    out.extend(seo_files(model))
    return out


def referenced_assets(model):
    """Asset names referenced by some block (plus header logo -- stated
    deviation, plus every collection item's asset-kind field: an item page's
    hero image is referenced from model.items, not from a block)."""
    names = set()

    def scan(blocks):
        # recursive: images nested in section/container/columns/column count
        # too -- a top-level-only walk silently dropped them from the export
        for b in blocks if isinstance(blocks, list) else []:
            if not isinstance(b, dict):
                continue
            t = b.get("type")
            # v2 nodes keep fields in props; flat fallback keeps v1-shaped
            # hand-edited models working (same view as registry.validate._view)
            f = b.get("props") if isinstance(b.get("props"), dict) else b
            if t in ("image", "image_button") and f.get("asset"):
                names.add(str(f["asset"]))
            elif t == "gallery":
                gnames = f.get("assets")
                if isinstance(gnames, list):
                    for n in gnames:
                        if isinstance(n, str):
                            names.add(n)
            kids = b.get("children")
            if isinstance(kids, list):
                scan(kids)

    for p in model.get("pages", []):
        if not isinstance(p, dict):
            continue
        scan(p.get("blocks"))
        for ov in (p.get("header_override"),):
            if isinstance(ov, dict) and ov.get("logo_asset"):
                names.add(str(ov["logo_asset"]))
    for top in (model.get("header"), model.get("footer")):
        if isinstance(top, dict) and top.get("logo_asset"):
            names.add(str(top["logo_asset"]))
    for coll in C.collections_of(model):
        asset_keys = [f.get("key") for f in C.fields_of(coll)
                      if f.get("kind") == "asset"]
        for item in C.items_of(model, coll.get("key")):
            for k in asset_keys:
                v = (item.get("fields") or {}).get(k)
                if isinstance(v, str) and v:
                    names.add(v)
    return names


def do_export(model):
    """Write the rendered set to disk, atomically. Returns dict for the HTTP
    response.

    Plan 8.3: never rmtree-then-write in place -- /export-view and
    /export/<rel> would see a half-written tree, and two concurrent exports
    would race. Build into export.tmp.<pid>/, then swap: old tree aside as
    export.prev/, tmp renamed into place, prev dropped."""
    files = build_export_map(model)   # render BEFORE touching the old tree
    parent = paths.EXPORT_DIR.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp = paths.EXPORT_DIR.with_name(paths.EXPORT_DIR.name + ".tmp.%d" % os.getpid())
    prev = paths.EXPORT_DIR.with_name(paths.EXPORT_DIR.name + ".prev")
    shutil.rmtree(str(tmp), ignore_errors=True)
    shutil.rmtree(str(prev), ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        for name, data in files:
            dest = tmp / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if name.startswith("assets/"):
                src = paths.ASSETS_DIR / name[len("assets/"):]
                shutil.copy2(str(src), str(dest))
            else:
                dest.write_bytes(data)
        if paths.EXPORT_DIR.is_dir():
            paths.EXPORT_DIR.rename(str(prev))   # swap, never rmtree-first
        tmp.rename(str(paths.EXPORT_DIR))
    finally:
        shutil.rmtree(str(tmp), ignore_errors=True)
        shutil.rmtree(str(prev), ignore_errors=True)
    return {"ok": True, "files": [n for n, _ in files], "path": str(paths.EXPORT_DIR)}


def make_zip(model):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in build_export_map(model):
            zf.writestr(name, data)
    return buf.getvalue()