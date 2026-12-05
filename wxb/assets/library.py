"""Asset lifecycle: upload bookkeeping, delete, orphan sweep, thumb links.

referenced_assets (in wxb/export.py) misses anything referenced only from
custom_html -- that is unfixable in general -- so the prune is deliberately
CONSERVATIVE: it only removes files that are not in model.assets at all.
Dedup-by-hash and server-side thumbnails are out (plan 10.1: the browser
generates thumbs at upload time and posts them back).
"""

import re

from .. import paths, store
from .sniff import read_image_size

THUMB_NAME_RE = re.compile(r"\A(.+)\.\d+\.(webp|png|jpg|jpeg)\Z")


def upload_record(name, data):
    """The model.assets entry for a fresh upload: timestamps, size, and
    header-sniffed intrinsic dimensions (None when unparseable)."""
    entry = {"uploaded": store.iso_now(), "bytes": len(data)}
    size = read_image_size(data)
    if size:
        entry["width"], entry["height"] = size
    return entry


def link_thumb(model, name):
    """If `name` looks like "<base>.<w>.webp", record it as the thumb of its
    base asset (browser-generated thumbnails, plan 10.1)."""
    m = THUMB_NAME_RE.match(name or "")
    if not m:
        return False
    base = m.group(1)
    assets = model.get("assets")
    if isinstance(assets, dict) and base in assets:
        assets[base]["thumb"] = name
        return True
    return False


def delete_asset(name):
    """Remove one asset: file + model entry (+ any thumb entries pointing at
    it). Returns (ok, error)."""
    with store.LOCK:
        model = store.load_model()
        if not isinstance(model, dict):
            return False, "no project loaded"
        assets = model.get("assets")
        if not isinstance(assets, dict) or name not in assets:
            return False, "asset not in model.assets"
        entry = assets.pop(name)
        thumb = entry.get("thumb") if isinstance(entry, dict) else None
        if isinstance(thumb, str):
            assets.pop(thumb, None)
        for other in list(assets.values()):
            if isinstance(other, dict) and other.get("thumb") == name:
                other.pop("thumb", None)
        f = paths.ASSETS_DIR / name
        if f.is_file():
            f.unlink()
        if isinstance(thumb, str):
            tf = paths.ASSETS_DIR / thumb
            if tf.is_file():
                tf.unlink()
        store.save_model(model)
    return True, None


def sweep_orphans():
    """Delete files under site/assets that model.assets does not know about.
    Never touches referenced-but-listed assets (conservative prune)."""
    model = store.load_model()
    assets = (model or {}).get("assets") if isinstance(model, dict) else None
    known = set(assets) if isinstance(assets, dict) else set()
    removed = []
    if not paths.ASSETS_DIR.is_dir():
        return removed
    for f in sorted(paths.ASSETS_DIR.iterdir()):
        if f.is_file() and f.name not in known:
            f.unlink()
            removed.append(f.name)
    return removed