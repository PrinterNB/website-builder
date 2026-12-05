"""SEO outputs: robots.txt, sitemap.xml and the static 404 page.

Every function here is a no-op for models without site.url -- the export set
stays byte-identical to the pre-SEO behavior. site.url must be a non-empty
http(s) URL before anything absolute is emitted (never half-absolute URLs).
"""

from html import escape as html_escape
from urllib.parse import urlparse

from wxb import collections as C
from wxb import const, text


def site_url(model):
    """site.url when it is a non-empty absolute http(s) URL (trailing "/"
    stripped), else "". Read leniently -- anything else yields ""."""
    url = text.site_cfg(model)["url"]
    if not url:
        return ""
    low = url.lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        return ""
    try:
        parsed = urlparse(url)
    except ValueError:
        return ""
    if not parsed.netloc:
        return ""
    return url.rstrip("/")


def _page_entries(model):
    """[(export path, canonical URL path)] in page order -- the one
    deterministic ordering sitemap.xml and the per-page canonical both use."""
    out = []
    for p in model.get("pages", []):
        if not isinstance(p, dict):
            continue
        # item-template pages are never written as themselves (the collection
        # fan-out emits one document per item) -- advertising the template URL
        # would 404. Same skip as build_export_map.
        if C.is_template_page(p):
            continue
        key = str(p.get("key") or "")
        if not const.PAGE_KEY_RE.match(key):
            continue
        fname = text.export_name(model, key)
        url_path = fname[:-len("index.html")].rstrip("/") if fname.endswith("index.html") else fname
        out.append((fname, url_path))
    return out


def robots_txt(model):
    """robots.txt bytes: always emitted; the Sitemap line only when site.url
    is set (a sitemap we never emit must never be advertised)."""
    lines = ["User-agent: *", "Allow: /"]
    url = site_url(model)
    if url:
        lines.append("Sitemap: %s/sitemap.xml" % url)
    return ("\n".join(lines) + "\n").encode("utf-8")


def sitemap_xml(model):
    """sitemap.xml bytes, or None when site.url is unset/not http(s).
    Absolute URLs, page order, XML-escaped."""
    url = site_url(model)
    if not url:
        return None
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for _fname, url_path in _page_entries(model):
        loc = url + "/" + html_escape(url_path, quote=True)
        out.append("  <url><loc>%s</loc></url>" % loc)
    out.append("</urlset>")
    return ("\n".join(out) + "\n").encode("utf-8")


def not_found_html(model):
    """404.html bytes: a tiny static page linking back home (respecting the
    dirs/files home export name)."""
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    name = str(meta.get("name") or "Site")
    href = text.page_href("home", "", model)
    return ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="robots" content="noindex">\n'
            "<title>404 — %s</title>\n"
            '<link rel="stylesheet" href="style.css">\n'
            "</head>\n"
            '<body>\n<main class="content">\n'
            "<h1>Page not found</h1>\n"
            '<p><a href="%s">Back to the home page</a></p>\n'
            "</main>\n"
            "</body>\n"
            "</html>\n"
            % (html_escape(name, quote=True), html_escape(href, quote=True))).encode("utf-8")


def seo_files(model):
    """[(name, bytes)] appended to the export map. robots.txt and 404.html are
    ALWAYS emitted; sitemap.xml only when site.url is an http(s) URL. Models
    without site.url still get robots.txt + 404.html (identical for every such
    site -- deterministic bytes)."""
    out = [("robots.txt", robots_txt(model))]
    xml = sitemap_xml(model)
    if xml is not None:
        out.append(("sitemap.xml", xml))
    out.append(("404.html", not_found_html(model)))
    return out