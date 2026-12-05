"""Asset upload: name/extension/size/magic guards, then join model.assets."""

from . import const, paths, store


def sniff_image(data):
    """Magic bytes: JPEG FFD8 | PNG 89504E47 | GIF 'GIF8' | RIFF + WEBP@8:12."""
    if len(data) >= 2 and data[:2] == b"\xff\xd8":
        return True
    if len(data) >= 4 and data[:4] == b"\x89PNG":
        return True
    if len(data) >= 4 and data[:4] == b"GIF8":
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def handle_upload(name, data):
    """Returns a response dict (never raises)."""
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
        assets[name] = {"uploaded": store.iso_now(), "bytes": len(data)}
        rev = store.save_model(model)
    return {"ok": True, "asset": name, "rev": rev}