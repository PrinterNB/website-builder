"""Media block types: image, image_button, gallery, video."""

import urllib.parse
from html import escape as html_escape

from .. import const
from .. import text as T
from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of, anchor_ok

_md, esc = T._md, T.esc
chip = T.chip
safe_url = T.safe_url
asset_on_disk = T.asset_on_disk
asset_href = T.asset_href


def r_image(node, ctx):
    p = props_of(node)
    name = p.get("asset") or ""
    if not asset_on_disk(name):
        return chip("missing image: %s" % (name or "?"))
    width = p.get("width") or "medium"
    if width not in const.WIDTH_PCT:
        width = "medium"
    align = p.get("align") or "center"
    if align not in ("left", "center", "right"):
        align = "center"
    out = ['<figure class="img-align-%s">' % align]
    out.append('<img class="img-%s" src="%s" alt="%s">' % (width, html_escape(asset_href(name, ctx.base), quote=True), esc(p.get("alt", ""))))
    cap = p.get("caption")
    if cap:
        out.append('<figcaption class="img-caption">%s</figcaption>' % _md(esc(cap), ctx.model, ctx.base))
    out.append("</figure>")
    return "".join(out)


def r_image_button(node, ctx):
    p = props_of(node)
    name = p.get("asset") or ""
    if not asset_on_disk(name):
        return chip("missing image: %s" % (name or "?"))
    width = p.get("width") or "medium"
    if width not in ("small", "medium", "wide"):
        width = "medium"
    shape = p.get("shape") or "square"
    if shape not in ("square", "rounded"):
        shape = "square"
    label = p.get("label") or p.get("alt") or ""
    if p.get("to") is not None:
        key = str(p.get("to"))
        if key not in ctx.page_keys():
            return chip("Broken link: %s" % key)
        anchor = p.get("anchor") if anchor_ok(p.get("anchor")) else None
        href = T.anchored_href(key, ctx.base, anchor, ctx.model)
    elif p.get("url") is not None:
        href = safe_url(p.get("url"))
        if href is None:
            return chip("unsafe link: %s" % label)
    else:
        return chip("Broken link: (no target)")
    classes = "img-button img-%s shape-%s" % (width, shape)
    # <a> directly wraps <img>: the exported grep for '<a' finds it here.
    return ('<a class="%s" href="%s"><img class="img-%s" src="%s" alt="%s">'
            '<span class="sr-only">%s</span></a>'
            % (classes, html_escape(href, quote=True), width,
               html_escape(asset_href(name, ctx.base), quote=True), esc(p.get("alt", "")), esc(label)))


def r_gallery(node, ctx):
    """CSS grid of assets. Each name must be in model["assets"] AND on disk;
    otherwise an inline chip stands in for the cell. 12-asset cap, 2-4 columns."""
    p = props_of(node)
    known = ctx.model.get("assets") if isinstance(ctx.model.get("assets"), dict) else {}
    names = p.get("assets")
    if not isinstance(names, list):
        return chip("bad gallery: assets must be a list")
    names = names[:12]
    cols = p.get("columns", 3)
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
                         % (html_escape(asset_href(name, ctx.base), quote=True), esc(name)))
        else:
            cells.append(chip("missing asset: %s" % (name or "?")))
    out = ['<figure class="gallery-fig">', '<div class="gallery gallery-%d">%s</div>' % (cols, "".join(cells))]
    cap = p.get("caption")
    if cap:
        out.append('<figcaption class="gallery-caption">%s</figcaption>' % _md(esc(cap), ctx.model, ctx.base))
    out.append("</figure>")
    return "".join(out)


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


def r_video(node, ctx):
    """Embeddable links -> lazy 16:9 iframe (NEVER a <script>; the iframe is an
    external document). Anything else -> styled a11y-named link card."""
    p = props_of(node)
    raw = p.get("url")
    href = safe_url(raw)
    if href is None:
        return chip("bad video link: %s" % (raw or "?"))
    title = str(p.get("title") or "").strip()
    embed = video_embed_src(href)
    if embed:
        return ('<div class="video-frame"><iframe class="video-iframe" loading="lazy" '
                'src="%s" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" '
                'allowfullscreen title="%s"></iframe></div>'
                % (html_escape(embed, quote=True), esc(title or "Video")))
    return ('<a class="video-card" href="%s" target="_blank" rel="noopener">%s</a>'
            % (html_escape(href, quote=True), esc(title or href)))


_WIDTH_IMAGE = (("small", "small"), ("medium", "medium"), ("wide", "wide"), ("full", "full"))
_WIDTH_BTN = (("small", "small"), ("medium", "medium"), ("wide", "wide"))
_ALIGN = (("left", "Left"), ("center", "Centre"), ("right", "Right"))

register(BlockSpec(type="image", label="Image", icon="image", group="Image", order=10,
                   blurb="A picture with optional caption", render=r_image,
                   fields=(
                       FieldSpec("asset", "asset", "Image", options_from="assets",
                                 required=True, group="Content"),
                       FieldSpec("alt", "text", "Alt text", default="",
                                 help="Described by screen readers; describe the image"),
                       FieldSpec("caption", "textarea", "Caption", default="", md=True),
                       FieldSpec("width", "enum", "Width", default="medium", group="Style",
                                 options=_WIDTH_IMAGE),
                       FieldSpec("align", "enum", "Alignment", default="center", group="Style",
                                 options=_ALIGN),
                   )))
register(BlockSpec(type="image_button", label="Photo button", icon="image_button", group="Button", order=20,
                   blurb="A clickable image linking to a page or URL", render=r_image_button,
                   fields=(
                       FieldSpec("asset", "asset", "Image", options_from="assets",
                                 required=True, group="Content"),
                       FieldSpec("label", "text", "Label", default="Open",
                                 help="Screen-reader text for the link"),
                       FieldSpec("alt", "text", "Alt text", default=""),
                       FieldSpec("link", "link", "Link target", options_from="pages",
                                 required=True),
                       FieldSpec("width", "enum", "Width", default="medium", group="Style",
                                 options=_WIDTH_BTN),
                       FieldSpec("shape", "enum", "Shape", default="square", group="Style",
                                 options=(("square", "Square"), ("rounded", "Rounded"))),
                   )))
register(BlockSpec(type="gallery", label="Gallery", icon="gallery", group="Gallery", order=10,
                   blurb="A grid of images from the media library", render=r_gallery,
                   fields=(
                       FieldSpec("assets", "asset_list", "Images", options_from="assets",
                                 required=True, max_items=12),
                       FieldSpec("columns", "enum", "Columns", default=3,
                                 options=((2, "2"), (3, "3"), (4, "4"))),
                       FieldSpec("caption", "textarea", "Caption", default="", md=True),
                   )))
register(BlockSpec(type="video", label="Video", icon="video", group="Video & Music", order=10,
                   blurb="YouTube/Vimeo embed, or a link card for anything else", render=r_video,
                   fields=(
                       FieldSpec("url", "url", "Video link", required=True,
                                 help="YouTube or Vimeo link embeds; anything else becomes a link card"),
                       FieldSpec("title", "text", "Title", default="Video"),
                   )))