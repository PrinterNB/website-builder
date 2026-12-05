"""Static file resolution for everything under ui/.

Replaces the old two-entry UI_WHITELIST: any real file under ui/ is servable,
but the resolver refuses absolute paths, ".." segments, and anything that
resolves outside the ui/ root (symlinks included). Dev tool: served files are
no-cache so editor edits land on refresh.
"""

from pathlib import Path

from .. import paths

MIME_TYPES = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    "gif": "image/gif", "webp": "image/webp", "html": "text/html; charset=utf-8",
    "css": "text/css; charset=utf-8", "js": "text/javascript; charset=utf-8",
    "mjs": "text/javascript; charset=utf-8", "json": "application/json",
    "svg": "image/svg+xml", "ico": "image/x-icon", "txt": "text/plain; charset=utf-8",
    "woff": "font/woff", "woff2": "font/woff2", "map": "application/json",
}

DEFAULT_MIME = "application/octet-stream"


def guess_type(name):
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return MIME_TYPES.get(ext, DEFAULT_MIME)


def resolve_ui_path(relpath):
    """Map a URL tail to a real file under ui/, or None."""
    if not relpath or relpath.startswith("/"):
        return None
    parts = [p for p in relpath.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        return None
    root = paths.UI_DIR.resolve()
    target = (root / Path(*parts)).resolve() if parts else None
    if target is None or not target.is_file():
        return None
    if root not in target.parents:
        return None
    return target