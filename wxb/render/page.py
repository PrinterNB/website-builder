"""Full-page rendering: the ONE renderer for both preview and export."""

import json
from html import escape as html_escape

from .. import text
from .blocks import render_node, button_html, props_of
from .ctx import RenderCtx

esc = text.esc
_md = text._md
asset_on_disk = text.asset_on_disk
asset_href = text.asset_href


def _goatcounter_tag(model):
    """GoatCounter analytics snippet for meta.custom_code.analytics_id, or "".
    The id is whitelisted to [A-Za-z0-9_-] before interpolation, so nothing
    else can reach the script src."""
    import re
    _head, _body, aid = _custom_code(model)
    aid = aid.strip()
    if not aid or not re.fullmatch(r"[A-Za-z0-9_-]+", aid):
        return ""
    return ('<script data-goatcounter="https://%s.goatcounter.com/count" async '
            'src="//gc.zgo.at/count.js"></script>' % aid)


def _custom_code(model):
    """meta.custom_code read leniently: {"head": "", "body_end": "",
    "analytics_id": ""}."""
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    cc = meta.get("custom_code")
    if not isinstance(cc, dict):
        cc = {}
    return (str(cc.get("head") or ""), str(cc.get("body_end") or ""),
            str(cc.get("analytics_id") or ""))


def _seo_head(model, page, key, ctx, url_path=None):
    """Extra <head> lines for the EXPORT base only (base == "" AND site.url
    set): canonical link, page seo overrides, and (home page) a WebSite
    JSON-LD block. Empty list for preview or URL-less sites -- those pages
    must stay byte-identical to the pre-SEO renderer."""
    from ..export.seo import site_url
    # Export bases only -- including the "../" chains a nested collection
    # document renders with. Preview never gets a canonical.
    if text.is_preview_base(ctx.base):
        return []
    url = site_url(model)
    if not url:
        return []
    out = []
    if url_path is None or ctx.doc_path:
        # ctx.doc_path is the AUTHORITATIVE export path for generated
        # collection documents (it already reflects slug-collision
        # disambiguation and synthetic listing keys, which a canonical built
        # from the page key cannot know about).
        fname = ctx.doc_path or text.export_name(model, key)
        url_path = (fname[:-len("index.html")].rstrip("/")
                    if fname.endswith("index.html") else fname)
    out.append('<link rel="canonical" href="%s">'
               % html_escape(url + "/" + url_path, quote=True))
    seo = page.get("seo") if isinstance(page.get("seo"), dict) else {}
    desc = str(seo.get("description") or "").strip()
    if desc:
        out.append('<meta name="description" content="%s">' % html_escape(desc, quote=True))
    if seo.get("noindex") is True:
        out.append('<meta name="robots" content="noindex">')
    if key == "home":
        ld = json.dumps({"@context": "https://schema.org", "@type": "WebSite",
                         "name": str(model.get("meta", {}).get("name") or "Site"),
                         "url": url},
                        ensure_ascii=False, sort_keys=True)
        out.append('<script type="application/ld+json">%s</script>'
                   % html_escape(ld, quote=False))
    return out


def _item_title(model, page, ctx):
    """The item's title for <title>, or "" when there is no collection/item."""
    from .. import collections as C
    key = page.get("collection") if isinstance(page, dict) else None
    if not key or ctx.item is None:
        return ""
    return C.item_title(model, key, ctx.item)


def _item_url_path(model, page, ctx):
    """The canonical URL path of an item page ("<posts>/<slug>"), or None for
    an ordinary page -- which keeps _seo_head on its existing path."""
    from .. import collections as C
    key = page.get("collection") if isinstance(page, dict) else None
    if not key or ctx.item is None:
        return None
    slug = C.item_slug(model, key, ctx.item)
    return "%s/%s" % (key, slug)


def _blocks_and_css(page, ctx):
    blocks_out, css_out = [], []
    blocks = page.get("blocks")
    if not isinstance(blocks, list):
        blocks = []
    for b in blocks:
        blocks_out.append(render_node(b, ctx))
        if isinstance(b, dict) and b.get("type") == "custom_html" and props_of(b).get("css"):
            css_out.append(str(props_of(b)["css"]))
    return blocks_out, css_out


def render_main_payload(model, key, base="/preview/"):
    """Everything wb:patch-main needs to refresh the live page in place: the
    <main class="content"> inner HTML (edit-mode wrappers included), the header
    and footer elements (menu/text edits live there), and the collected
    custom_css. Same renderer path as render_page, so bytes agree."""
    ctx = RenderCtx(model, base, True)
    pages = [p for p in model.get("pages", []) if isinstance(p, dict)]
    page = next((p for p in pages if p.get("key") == key), None)
    if page is None:
        return None
    header = page.get("header_override")
    if not isinstance(header, dict):
        header = model.get("header") if isinstance(model.get("header"), dict) else {}
    footer = page.get("footer_override")
    if not isinstance(footer, dict):
        footer = model.get("footer") if isinstance(model.get("footer"), dict) else {}
    blocks_out, css_out = _blocks_and_css(page, ctx)
    return {"html": "\n".join(blocks_out), "css": "\n".join(css_out),
            "header": header_html(header, ctx), "footer": footer_html(footer, ctx)}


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


def render_page(model, key, base, edit=False, item=None, collection=None,
                doc_path=None):
    """Render page `key` as a full HTML document. base "" -> EXPORT-relative URLs;
    base "/preview/" -> preview URLs. Deterministic: preview?base=export and the
    exported file are byte-for-byte identical -- and callers MUST force edit=False
    whenever base is the export base (the preview route does), which is what makes
    the overlay structurally unable to leak into exports. `model` must be v2
    (load_model migrates); v1-shaped nodes still render via the props fallback.

    `item` (a collection item) turns an item-template page into ONE item's
    document: every `ref` binding resolves against it. The exporter calls this
    once per published item; ordinary pages never pass it. `doc_path` is where
    the document lands in the export, which is what a collection_list needs to
    link to its siblings."""
    if doc_path is None and base == "":
        doc_path = text.export_name(model, key)
    ctx = RenderCtx(model, base, edit, item=item, collection=collection,
                    doc_path=doc_path)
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

    blocks_out, css_out = _blocks_and_css(page, ctx)

    cc_head, cc_body_end, _aid = _custom_code(model)
    seo = page.get("seo") if isinstance(page.get("seo"), dict) else {}
    # An item page is titled by its ITEM, not by the template: "<post> — Site".
    # The template's own title is the fallback (an item with no title field).
    item_title = _item_title(model, page, ctx) if ctx.in_item else ""
    title = str(seo.get("title") or "").strip()
    if not title:
        title = "%s — %s" % (item_title or str(page.get("title") or ""), name)

    head = ['<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            "<title>%s</title>" % esc(title),
            '<link rel="stylesheet" href="%s">' % html_escape(base + "style.css", quote=True)]
    head.extend(_seo_head(model, page, key, ctx, url_path=_item_url_path(model, page, ctx)))
    custom_css = "\n".join(css_out)
    if custom_css:
        # edit mode gives the <style> an id so wb:patch-main can swap it in place
        head.append('<style id="wb-custom-css">%s</style>' % custom_css if ctx.edit
                    else "<style>%s</style>" % custom_css)
    if ctx.edit:
        # editor canvas runtime: served into the frame, never part of any export
        head.append('<link rel="stylesheet" href="/preview/editor.css">')
        head.append('<script src="/preview/editor-runtime.js" defer></script>')
    head.append("<!-- custom_html injects markup verbatim; with scripts allowed by the "
                "preview sandbox, its script tags run both live and in exported files. -->")
    if cc_head.strip():
        # THIRD raw-injection surface (alongside custom_html and the editor
        # runtime): meta.custom_code.head goes into <head> VERBATIM, in both
        # preview and export. The user owns this string; it is their markup.
        head.append(cc_head)

    tail = []
    if cc_body_end.strip():
        # raw-injection surface #3, body half: verbatim before </body>,
        # preview AND export alike.
        tail.append(cc_body_end)
    goat = _goatcounter_tag(model)
    if goat:
        tail.append(goat)

    parts = ["<!DOCTYPE html>", '<html lang="%s">' % html_escape(lang, quote=True), "<head>"] + head + \
            ["</head>", "<body>", header_html(header, ctx),
             '<main class="content">'] + blocks_out + ["</main>", footer_html(footer, ctx)] + \
            tail + ["</body>", "</html>"]
    return "\n".join(parts)