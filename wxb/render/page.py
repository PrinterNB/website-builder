"""Full-page rendering: the ONE renderer for both preview and export."""

from html import escape as html_escape

from .. import text
from .blocks import render_node, button_html, props_of
from .ctx import RenderCtx

esc = text.esc
_md = text._md
asset_on_disk = text.asset_on_disk
asset_href = text.asset_href


def header_html(header, ctx):
    out = ['<header class="site-header">']
    title = header.get("title")
    if title:
        out.append('<div class="site-title">%s</div>' % esc(title))
    sub = header.get("subtitle")
    if sub:
        out.append('<div class="site-subtitle">%s</div>' % esc(sub))
    logo = header.get("logo_asset")
    if logo and asset_on_disk(str(logo)):
        out.append('<img class="logo" src="%s" alt="">' % html_escape(asset_href(str(logo), ctx.base), quote=True))
    btns = header.get("buttons")
    if isinstance(btns, list) and btns:
        out.append('<nav class="header-buttons">%s</nav>' % "".join(button_html(x, ctx) for x in btns))
    out.append("</header>")
    return "".join(out)


def footer_html(footer, ctx):
    out = ['<footer class="site-footer">']
    footer_text = footer.get("text")
    if footer_text:
        out.append('<div class="footer-text">%s</div>' % _md(esc(footer_text), ctx.model, ctx.base))
    btns = footer.get("buttons")
    if isinstance(btns, list) and btns:
        out.append('<nav class="footer-buttons">%s</nav>' % "".join(button_html(x, ctx) for x in btns))
    out.append("</footer>")
    return "".join(out)


def render_page(model, key, base):
    """Render page `key` as a full HTML document. base "" -> EXPORT-relative URLs;
    base "/preview/" -> preview URLs. Deterministic: preview?base=export and the
    exported file are byte-for-byte identical. `model` must be v2 (load_model
    migrates); v1-shaped nodes still render because props_of falls back to {}."""
    ctx = RenderCtx(model, base)
    pages = [p for p in model.get("pages", []) if isinstance(p, dict)]
    page = next((p for p in pages if p.get("key") == key), None)
    if page is None:
        return None
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    name = str(meta.get("name") or "Site")
    lang = str(meta.get("language") or "en")

    header = page.get("header_override")
    if not isinstance(header, dict):
        header = model.get("header") if isinstance(model.get("header"), dict) else {}
    footer = page.get("footer_override")
    if not isinstance(footer, dict):
        footer = model.get("footer") if isinstance(model.get("footer"), dict) else {}

    blocks_out, css_out = [], []
    blocks = page.get("blocks")
    if not isinstance(blocks, list):
        blocks = []
    for b in blocks:
        blocks_out.append(render_node(b, ctx))
        if isinstance(b, dict) and b.get("type") == "custom_html" and props_of(b).get("css"):
            css_out.append(str(props_of(b)["css"]))

    head = ['<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>%s</title>" % esc("%s — %s" % (str(page.get("title") or ""), name)),
            '<link rel="stylesheet" href="%s">' % html_escape(base + "style.css", quote=True)]
    custom_css = "\n".join(css_out)
    if custom_css:
        head.append("<style>%s</style>" % custom_css)
    head.append("<!-- custom_html injects markup verbatim; with scripts allowed by the "
                "preview sandbox, its script tags run both live and in exported files. -->")

    parts = ["<!DOCTYPE html>", '<html lang="%s">' % html_escape(lang, quote=True), "<head>"] + head + \
            ["</head>", "<body>", header_html(header, ctx),
             '<main class="content">'] + blocks_out + ["</main>", footer_html(footer, ctx),
             "</body>", "</html>"]
    return "\n".join(parts)