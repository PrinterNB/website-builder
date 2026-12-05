"""default_block(type): server-owned defaults for every block type.

Dynamic sentinels are resolved against the current model:
  __firstPageKey -> first page key, or "home" when there are no pages
  __firstAsset   -> first asset name, or "" when there are none
  __firstAssets  -> up to three asset names (gallery default)
  __now          -> iso timestamp
"""

import copy

from ..migrate import new_id
from ..store import iso_now
from . import get

_DEFAULT_PROPS = {
    "heading": {"text": "New heading", "level": 1},
    "paragraph": {"text": ("New paragraph. Supports **bold**, *italic*, "
                           "[a link](to:__firstPageKey) and [ext](https://example.com).")},
    "image": {"asset": "__firstAsset", "alt": "", "width": "medium",
              "align": "center", "caption": ""},
    "button": {"label": "Open", "style": "pill", "to": "__firstPageKey"},
    "image_button": {"asset": "__firstAsset", "alt": "", "label": "Open",
                     "width": "medium", "shape": "rounded", "to": "__firstPageKey"},
    "divider": {},
    "quote": {"text": "A thought worth quoting.", "attribution": "Someone"},
    "contact_card": {"lines": [{"label": "Email", "value": "me@example.com", "url": ""}]},
    "social_links": {"items": [{"network": "Mastodon", "url": "https://", "label": "Mastodon"}]},
    "custom_html": {"html": '<div class="custom-note">\n  <p>Replace this with your own markup.</p>\n</div>',
                    "css": ".custom-note {\n  padding: 12px;\n}"},
    "strip": {"bg": "#e9ede9", "text": "New strip — click here",
              "align": "center", "height": "medium"},
    "gallery": {"assets": "__firstAssets", "columns": 3, "caption": ""},
    "box": {"variant": "outline", "title": "Note", "lines": ["First line", "Second line"]},
    "list": {"ordered": False, "items": ["First", "Second", "Third"]},
    "video": {"url": "https://www.youtube.com/watch?v=REPLACE_ME", "title": "Video"},
    "anchor": {"name": "section"},
    "form": {"fields": [{"key": "name", "label": "Name", "type": "text",
                         "required": True, "options": []},
                        {"key": "email", "label": "Email", "type": "email",
                         "required": True, "options": []},
                        {"key": "message", "label": "Message", "type": "textarea",
                         "required": True, "options": []}],
             "mode": "netlify", "endpoint": "", "method": "post",
             "form_name": "contact", "submit_label": "Send",
             "success_message": "Thanks — your message is on its way."},
    "collection_list": {"collection": "__firstCollection", "sort": "date",
                        "limit": 0, "paginate": False, "layout": "list",
                        "date_format": "medium"},
    "collection_item": {"collection": "", "date_format": "medium"},
}


def _first_page_key(model):
    pages = (model or {}).get("pages")
    if isinstance(pages, list):
        for p in pages:
            if isinstance(p, dict) and isinstance(p.get("key"), str) and p["key"]:
                return p["key"]
    return "home"


def _first_collection(model):
    colls = (model or {}).get("collections")
    if isinstance(colls, list):
        for c in colls:
            if isinstance(c, dict) and isinstance(c.get("key"), str) and c["key"]:
                return c["key"]
    return ""


def _asset_names(model, n):
    assets = (model or {}).get("assets")
    out = []
    if isinstance(assets, dict):
        for k in assets:
            out.append(k)
            if len(out) >= n:
                break
    return out


def _resolve(value, model):
    if isinstance(value, str):
        if value == "__firstPageKey":
            return _first_page_key(model)
        if value == "__firstAsset":
            names = _asset_names(model, 1)
            return names[0] if names else ""
        if value == "__firstAssets":
            return _asset_names(model, 3)
        if value == "__now":
            return iso_now()
        if value == "__firstCollection":
            return _first_collection(model)
        # sentinels may also be embedded inside longer strings (paragraph text)
        out = value
        if "__firstPageKey" in out:
            out = out.replace("__firstPageKey", _first_page_key(model))
        if "__now" in out:
            out = out.replace("__now", iso_now())
        return out
    if isinstance(value, dict):
        return {k: _resolve(v, model) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v, model) for v in value]
    return value


def default_block(type_name, model=None):
    """A fresh v2 node for `type_name`, sentinels resolved, id minted.
    Unknown types yield a bare {id, type, props:{}} node."""
    spec = get(type_name)
    props = copy.deepcopy(_DEFAULT_PROPS.get(type_name, {}))
    props = _resolve(props, model)
    node = {"id": new_id("b"), "type": type_name, "props": props}
    if spec is not None and spec.container:
        node["children"] = []
    return node