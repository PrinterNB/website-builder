"""Text safety and link/asset helpers: escaping first, chips for the broken."""

from html import escape as html_escape

from . import const, paths


def esc(value):
    """html.escape FIRST; every user string passes through here before substitution."""
    return html_escape(str(value), quote=True)


def chip(text):
    """Visible placeholder: missing asset, dead internal link, unknown block."""
    return '<span class="chip">[%s]</span>' % html_escape(str(text), quote=True)


def safe_url(url):
    """Allow http/https/mailto; reject javascript:/data:/file: and everything
    else (unsafe -> caller renders the label as plain text, no link)."""
    u = str(url or "").strip()
    if not u:
        return None
    m = const.SCHEME_RE.match(u)
    if m and m.group(1).lower() in ("http", "https", "mailto"):
        return u
    return None


def site_cfg(model):
    """model["site"] read LENIENTLY: {"url": "", "url_style": "files"}."""
    site = model.get("site") if isinstance(model, dict) else None
    if not isinstance(site, dict):
        site = {}
    return {"url": str(site.get("url") or "").strip(),
            "url_style": site.get("url_style") or "files"}


def page_slug(model, key):
    """page["slug"] for `key`: a non-empty string, else "" (fall back to the key)."""
    for p in (model or {}).get("pages", []) if isinstance(model, dict) else []:
        if isinstance(p, dict) and p.get("key") == key:
            slug = p.get("slug")
            if isinstance(slug, str) and slug.strip():
                return slug.strip()
    return ""


def export_name(model, key):
    """The export filename for page `key`: "index.html" for the home page;
    dirs style ("<slug or key>/index.html"); files style "<key>.html"."""
    if key == "home":
        return "index.html"
    if site_cfg(model)["url_style"] == "dirs":
        return (page_slug(model, key) or key) + "/index.html"
    return key + ".html"


def is_preview_base(base):
    """True for the preview base ("/preview/"), False for every EXPORT base.

    An export base is relative: "" at the site root, "../" for a document one
    folder down (a collection listing), "../../" for an item page. Only the
    preview base is absolute, and only it keeps the <key>.html URL shape --
    exports go through export_name so home is always index.html."""
    return str(base or "").startswith("/")


def page_href(key, base, model=None):
    """Internal link target. Export base ("" or a "../" chain): home page lands
    on index.html, other pages through export_name (dirs style gives
    "<slug>/index.html"), prefixed by however deep this document is.
    base "/preview/" (preview): every key keeps its own <key>.html URL."""
    if not is_preview_base(base):
        prefix = str(base or "")
        if key == "home":
            return prefix + "index.html"
        if model is not None:
            return prefix + export_name(model, key)
        return prefix + key + ".html"
    return base + key + ".html"


def cache_stamp():
    """Version token for preview-mode anchor URLs: changes whenever project.json
    is rewritten. Only ever interpolated when base is the PREVIEW base, so the
    exported bytes (base "") never contain it and stay byte-diffable."""
    try:
        return int(paths.PROJECT_PATH.stat().st_mtime)
    except OSError:
        return 1


def anchored_href(key, base, anchor, model=None):
    """Internal href + optional "#anchor". Export: "about.html#pricing".
    Preview: "/preview/about.html?v=N#pricing" -- cache-bust BEFORE the hash so
    the browser refetches instead of jumping inside a possibly stale page."""
    href = page_href(key, base, model)
    if not anchor:
        return href
    if is_preview_base(base):
        return href + "?v=%d#%s" % (cache_stamp(), anchor)
    return href + "#" + anchor


def page_keys(model):
    return {p.get("key") for p in model.get("pages", []) if isinstance(p, dict)}


def asset_on_disk(name):
    return bool(name) and bool(const.ASSET_NAME_RE.match(name)) and (paths.ASSETS_DIR / name).is_file()


def asset_href(name, base):
    return base + "assets/" + name


def _md(escaped, model, base):
    """Mini-markdown AFTER escaping: **b** <strong>, *i* <em>,
    [label](to:key) internal, [label](url) external. Emits only fixed
    attribute-free tags; every href goes through safe_url/page_href."""
    known = page_keys(model)

    def repl(m):
        label, target = m.group(1), m.group(2)
        if target.startswith("to:"):
            k = target[3:]
            if k not in known:
                return chip("Broken link: %s" % k)
            return '<a href="%s">%s</a>' % (html_escape(page_href(k, base, model), quote=True), label)
        u = safe_url(target)
        if u is None:
            return label
        return '<a href="%s">%s</a>' % (html_escape(u, quote=True), label)

    s = const.BOLD_RE.sub(r"<strong>\1</strong>", escaped)
    s = const.EM_RE.sub(r"<em>\1</em>", s)
    return const.MD_LINK_RE.sub(repl, s)