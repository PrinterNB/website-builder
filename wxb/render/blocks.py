"""Block renderers: every renderer is (b, model, base) -> str."""

import urllib.parse
from html import escape as html_escape

from .. import const, text
from .css import css_color, hex_ok, rgba_of, strip_tint, theme_colors

esc = text.esc
chip = text.chip
safe_url = text.safe_url
anchored_href = text.anchored_href
page_keys = text.page_keys
asset_on_disk = text.asset_on_disk
asset_href = text.asset_href
_md = text._md


def r_heading(b, model, base):
    level = b.get("level", 2)
    if level not in (1, 2, 3):
        level = 2
    return "<h%d>%s</h%d>" % (level, _md(esc(b.get("text", "")), model, base), level)


def r_paragraph(b, model, base):
    return "<p>%s</p>" % _md(esc(b.get("text", "")), model, base)


def anchor_ok(value):
    """Optional "anchor" on a button: a page-key-shaped slug, else ignored."""
    return isinstance(value, str) and bool(const.PAGE_KEY_RE.match(value))


def button_html(b, model, base):
    label = _md(esc(b.get("label", "")), model, base)
    style = b.get("style", "pill")
    if style not in ("pill", "box"):
        style = "pill"
    extra = ' target="_blank" rel="noopener noreferrer"' if b.get("newtab") else ""
    if b.get("to") is not None:
        key = str(b.get("to"))
        if key not in page_keys(model):
            return chip("Broken link: %s" % key)
        anchor = b.get("anchor") if anchor_ok(b.get("anchor")) else None
        href = anchored_href(key, base, anchor)
    elif b.get("url") is not None:
        href = safe_url(b.get("url"))
        if href is None:
            return label  # unsafe URL: label as plain text, no link
    else:
        return chip("Broken link: (no target)")
    return '<a class="btn %s" href="%s"%s>%s</a>' % (style, html_escape(href, quote=True), extra, label)


def r_button_block(b, model, base):
    return button_html(b, model, base)


def r_image(b, model, base):
    name = b.get("asset") or ""
    if not asset_on_disk(name):
        return chip("missing image: %s" % (name or "?"))
    width = b.get("width") or "medium"
    if width not in const.WIDTH_PCT:
        width = "medium"
    align = b.get("align") or "center"
    if align not in ("left", "center", "right"):
        align = "center"
    out = ['<figure class="img-align-%s">' % align]
    out.append('<img class="img-%s" src="%s" alt="%s">' % (width, html_escape(asset_href(name, base), quote=True), esc(b.get("alt", ""))))
    cap = b.get("caption")
    if cap:
        out.append('<figcaption class="img-caption">%s</figcaption>' % _md(esc(cap), model, base))
    out.append("</figure>")
    return "".join(out)


def r_image_button(b, model, base):
    name = b.get("asset") or ""
    if not asset_on_disk(name):
        return chip("missing image: %s" % (name or "?"))
    width = b.get("width") or "medium"
    if width not in ("small", "medium", "wide"):
        width = "medium"
    shape = b.get("shape") or "square"
    if shape not in ("square", "rounded"):
        shape = "square"
    label = b.get("label") or b.get("alt") or ""
    if b.get("to") is not None:
        key = str(b.get("to"))
        if key not in page_keys(model):
            return chip("Broken link: %s" % key)
        anchor = b.get("anchor") if anchor_ok(b.get("anchor")) else None
        href = anchored_href(key, base, anchor)
    elif b.get("url") is not None:
        href = safe_url(b.get("url"))
        if href is None:
            return chip("unsafe link: %s" % label)
    else:
        return chip("Broken link: (no target)")
    classes = "img-button img-%s shape-%s" % (width, shape)
    # <a> directly wraps <img>: the exported grep for '<a' finds it here.
    return ('<a class="%s" href="%s"><img class="img-%s" src="%s" alt="%s">'
            '<span class="sr-only">%s</span></a>'
            % (classes, html_escape(href, quote=True), width,
               html_escape(asset_href(name, base), quote=True), esc(b.get("alt", "")), esc(label)))


def r_divider(b, model, base):
    return "<hr>"


def r_quote(b, model, base):
    out = ["<blockquote>", "<p>%s</p>" % _md(esc(b.get("text", "")), model, base)]
    attr = b.get("attribution")
    if attr:
        out.append('<footer class="attribution">%s</footer>' % _md(esc(attr), model, base))
    out.append("</blockquote>")
    return "".join(out)


def r_contact_card(b, model, base):
    lines = b.get("lines")
    if not isinstance(lines, list):
        return chip("bad contact card")
    out = ['<div class="contact-card">']
    for ln in lines:
        if not isinstance(ln, dict):
            continue
        label = '<span class="contact-label">%s</span>' % _md(esc(ln.get("label", "")), model, base)
        url = ln.get("url")
        if url is not None:
            href = safe_url(url)
            if href is None:
                value = "<span>%s</span>" % _md(esc(ln.get("value", "")), model, base)
            else:
                value = '<a href="%s">%s</a>' % (html_escape(href, quote=True), _md(esc(ln.get("value", "")), model, base))
        else:
            value = "<span>%s</span>" % _md(esc(ln.get("value", "")), model, base)
        out.append('<div class="contact-line">%s%s</div>' % (label, value))
    out.append("</div>")
    return "".join(out)


def r_social_links(b, model, base):
    items = b.get("items")
    if not isinstance(items, list):
        return chip("bad social list")
    out = ['<div class="social-links">']
    for it in items:
        if not isinstance(it, dict):
            continue
        text_out = it.get("label") or it.get("network") or ""
        href = safe_url(it.get("url"))
        if href is None:
            out.append('<span class="social-link">%s</span>' % _md(esc(text_out), model, base))
        else:
            out.append('<a class="social-link" href="%s">%s</a>' % (html_escape(href, quote=True), _md(esc(text_out), model, base)))
    out.append("</div>")
    return "".join(out)


def r_custom_html(b, model, base):
    """RAW by design: html is injected verbatim, css is collected into the page <style>."""
    return str(b.get("html") or "")


def r_strip(b, model, base):
    """Full-bleed band. The escape past the content column is pure CSS
    (.strip{width:100vw;margin-left:calc(50% - 50vw)}). bg: hex via css_color;
    missing/invalid -> a light tint of the theme accent (mixed with the page bg)."""
    color = css_color(b.get("bg"), "accent") if hex_ok(b.get("bg")) else strip_tint(model)
    height = b.get("height") or "medium"
    if height not in ("low", "medium", "tall"):
        height = "medium"
    align = b.get("align") or "center"
    if align not in ("left", "center", "right"):
        align = "center"
    return ('<div class="strip strip-%s align-%s" style="background:%s">%s</div>'
            % (height, align, html_escape(color, quote=True), _md(esc(b.get("text", "")), model, base)))


def r_gallery(b, model, base):
    """CSS grid of assets. Each name must be in model["assets"] AND on disk;
    otherwise an inline chip stands in for the cell. 12-asset cap, 2-4 columns."""
    known = model.get("assets") if isinstance(model.get("assets"), dict) else {}
    names = b.get("assets")
    if not isinstance(names, list):
        return chip("bad gallery: assets must be a list")
    names = names[:12]
    cols = b.get("columns", 3)
    try:
        cols = int(cols)
    except (TypeError, ValueError):
        cols = 3
    cols = max(2, min(4, cols))
    cols = min(cols, max(2, len(names)))  # never more columns than cells
    cells = []
    for name in names:
        name = str(name or "")
        if name in known and asset_on_disk(name):
            cells.append('<img class="gallery-cell" src="%s" alt="%s">'
                         % (html_escape(asset_href(name, base), quote=True), esc(name)))
        else:
            cells.append(chip("missing asset: %s" % (name or "?")))
    out = ['<figure class="gallery-fig">', '<div class="gallery gallery-%d">%s</div>' % (cols, "".join(cells))]
    cap = b.get("caption")
    if cap:
        out.append('<figcaption class="gallery-caption">%s</figcaption>' % _md(esc(cap), model, base))
    out.append("</figure>")
    return "".join(out)


def r_box(b, model, base):
    """Padded rounded panel. outline: 1.5px accent border, transparent bg;
    filled: accent bg + theme text color; soft: accent at ~12% opacity (inline
    rgba so it tracks whatever accent the theme carries)."""
    variant = b.get("variant") or "outline"
    if variant not in ("outline", "filled", "soft"):
        variant = "outline"
    style = ""
    if variant == "soft":
        accent, _page_bg = theme_colors(model)
        style = ' style="background:%s"' % html_escape(rgba_of(accent, 0.12), quote=True)
    out = ['<div class="box-panel box-%s"%s>' % (variant, style)]
    title = b.get("title")
    if title:
        out.append('<div class="box-title">%s</div>' % _md(esc(title), model, base))
    lines = b.get("lines")
    if isinstance(lines, list):
        for ln in lines:
            out.append('<p class="box-line">%s</p>' % _md(esc(ln), model, base))
    out.append("</div>")
    return "".join(out)


def r_list(b, model, base):
    items = b.get("items")
    if not isinstance(items, list):
        return chip("bad list: items must be a list")
    ordered = b.get("ordered") is True
    tag = "ol" if ordered else "ul"
    cls = "list-ordered" if ordered else "list-plain"
    return '<%s class="%s">%s</%s>' % (tag, cls,
                                       "".join("<li>%s</li>" % _md(esc(i), model, base) for i in items), tag)


def video_embed_src(url):
    """Cookie-light embed URL for YouTube watch/shorts/embed/v/live/youtu.be and
    player.vimeo.com/video links; None otherwise. The id is regex-anchored before
    interpolation, so nothing from an arbitrary URL reaches the iframe src."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return None
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path or ""
    if host == "youtu.be":
        vid = path.lstrip("/")
        if const.YT_ID_RE.match(vid):
            return "https://www.youtube-nocookie.com/embed/" + vid
    elif host in ("youtube.com", "m.youtube.com"):
        if path.startswith("/watch"):
            vid = (urllib.parse.parse_qs(parsed.query).get("v") or [""])[0]
            if const.YT_ID_RE.match(vid):
                return "https://www.youtube-nocookie.com/embed/" + vid
        else:
            m = const.YT_PATH_RE.match(path)
            if m:
                return "https://www.youtube-nocookie.com/embed/" + m.group(1)
    elif host == "player.vimeo.com":
        m = const.VIMEO_PATH_RE.match(path)
        if m:
            return "https://player.vimeo.com/video/" + m.group(1)
    return None


def r_video(b, model, base):
    """Embeddable links -> lazy 16:9 iframe (NEVER a <script>; the iframe is an
    external document). Anything else -> styled a11y-named link card."""
    raw = b.get("url")
    href = safe_url(raw)
    if href is None:
        return chip("bad video link: %s" % (raw or "?"))
    title = str(b.get("title") or "").strip()
    embed = video_embed_src(href)
    if embed:
        return ('<div class="video-frame"><iframe class="video-iframe" loading="lazy" '
                'src="%s" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" '
                'allowfullscreen title="%s"></iframe></div>'
                % (html_escape(embed, quote=True), esc(title or "Video")))
    return ('<a class="video-card" href="%s" target="_blank" rel="noopener">%s</a>'
            % (html_escape(href, quote=True), esc(title or href)))


def r_anchor(b, model, base):
    """Invisible in-page marker; name must be a page-key-shaped slug."""
    name = b.get("name")
    if not isinstance(name, str) or not const.PAGE_KEY_RE.match(name):
        return chip("bad anchor: %r" % name)
    return '<a id="%s"></a>' % html_escape(name, quote=True)


def render_block(b, model, base):
    if not isinstance(b, dict):
        return chip("unknown block")
    t = b.get("type")
    # built per call from module globals, exactly as the pre-split builder did
    # (Phase 1 replaces this dict with the block registry)
    fn = {"heading": r_heading, "paragraph": r_paragraph, "image": r_image,
          "button": r_button_block, "image_button": r_image_button, "divider": r_divider,
          "quote": r_quote, "contact_card": r_contact_card, "social_links": r_social_links,
          "custom_html": r_custom_html, "strip": r_strip, "gallery": r_gallery,
          "box": r_box, "list": r_list, "video": r_video, "anchor": r_anchor}.get(t)
    if fn is None:
        return chip("unknown block: %s" % t)
    try:
        return fn(b, model, base)
    except Exception:  # renderer invariant: visible placeholder, never a crash
        return chip("block failed: %s" % t)