"""Asset upload: name/extension/size/magic guards, then join model.assets.

Sniffing and the asset record itself live in wxb.assets (header-only image
sizes, thumb linking); this module is the endpoint glue: guards, the model
edit, and the response dict.
"""

from . import const, paths, store
from .assets import library, sniff

# re-exported: tests (and anything patching sniff_image) reach it here
sniff_image = sniff.sniff_image


def handle_upload(name, data, kind=None):
    """Returns a response dict (never raises). `kind` is the optional query
    parameter from the route; kind == "thumb" links the upload as the
    thumbnail of its base asset ("photo.640.webp" -> photo.png)."""
    if not isinstance(name, str) or not const.ASSET_NAME_RE.match(name) or name in (".", ".."):
        return {"ok": False, "error": "invalid name"}
    if not name.lower().endswith(const.IMG_EXTS):
        return {"ok": False, "error": "bad extension (want png/jpg/jpeg/gif/webp)"}
    if len(data) > const.MAX_UPLOAD:
        return {"ok": False, "error": "too large (max 25MB)"}
    if not data or not sniff_image(data):
        return {"ok": False, "error": "magic bytes don't look like png/jpg/gif/webp"}
    model = store.load_model()
    if not isinstance(model, dict):
        return {"ok": False, "error": "no project loaded"}
    with store.LOCK:
        (paths.ASSETS_DIR / name).write_bytes(data)
        assets = model.setdefault("assets", {})
        if not isinstance(assets, dict):
            return {"ok": False, "error": "assets must be an object"}
        assets[name] = library.upload_record(name, data)
        if kind == "thumb":
            library.link_thumb(model, name)
        rev = store.save_model(model)
    return {"ok": True, "asset": name, "rev": rev}