"""Contact block types: contact_card, social_links."""

from html import escape as html_escape

from .. import text as T
from ..registry import register, BlockSpec, FieldSpec
from ..render.blocks import props_of

_md, esc = T._md, T.esc


def r_contact_card(node, ctx):
    p = props_of(node)
    lines = p.get("lines")
    if not isinstance(lines, list):
        return T.chip("bad contact card")
    out = ['<div class="contact-card">']
    for ln in lines:
        if not isinstance(ln, dict):
            continue
        label = '<span class="contact-label">%s</span>' % _md(esc(ln.get("label", "")), ctx.model, ctx.base)
        url = ln.get("url")
        if url is not None:
            href = T.safe_url(url)
            if href is None:
                value = "<span>%s</span>" % _md(esc(ln.get("value", "")), ctx.model, ctx.base)
            else:
                value = '<a href="%s">%s</a>' % (html_escape(href, quote=True), _md(esc(ln.get("value", "")), ctx.model, ctx.base))
        else:
            value = "<span>%s</span>" % _md(esc(ln.get("value", "")), ctx.model, ctx.base)
        out.append('<div class="contact-line">%s%s</div>' % (label, value))
    out.append("</div>")
    return "".join(out)


def r_social_links(node, ctx):
    p = props_of(node)
    items = p.get("items")
    if not isinstance(items, list):
        return T.chip("bad social list")
    out = ['<div class="social-links">']
    for it in items:
        if not isinstance(it, dict):
            continue
        label = it.get("label") or it.get("network") or ""
        href = T.safe_url(it.get("url"))
        if href is None:
            out.append('<span class="social-link">%s</span>' % _md(esc(label), ctx.model, ctx.base))
        else:
            out.append('<a class="social-link" href="%s">%s</a>' % (html_escape(href, quote=True), _md(esc(label), ctx.model, ctx.base)))
    out.append("</div>")
    return "".join(out)


register(BlockSpec(type="contact_card", label="Contact card", icon="contact_card", group="Contact & Forms", order=10,
                   blurb="Labelled contact lines, optionally linked", render=r_contact_card,
                   fields=(
                       FieldSpec("lines", "objects", "Lines",
                                 default=[{"label": "Email", "value": "me@example.com", "url": ""}],
                                 fields=(FieldSpec("label", "text", "Label"),
                                         FieldSpec("value", "text", "Value"),
                                         FieldSpec("url", "url", "Link (optional)"))),
                   )))
register(BlockSpec(type="social_links", label="Social links", icon="social_links", group="Social", order=10,
                   blurb="A row of social/profile links", render=r_social_links,
                   fields=(
                       FieldSpec("items", "objects", "Links",
                                 default=[{"network": "Mastodon", "url": "https://", "label": "Mastodon"}],
                                 fields=(FieldSpec("network", "text", "Network"),
                                         FieldSpec("url", "url", "URL", required=True),
                                         FieldSpec("label", "text", "Label (optional)"))),
                   )))