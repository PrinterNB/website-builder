"""First-run seeding: a blank site -- one home page plus the site header and
footer, nothing else. build_demo_model() below stays as the schema-reference
model the tests build fixtures from; it is NOT what a new project starts as.
"""

import struct
import zlib

from . import migrate, paths, store


def make_png(width, height):
    """Tiny pure-stdlib PNG writer: zlib + struct only."""
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # filter: none
        for x in range(width):
            r = (x * 255) // max(1, width - 1)
            g = (y * 255) // max(1, height - 1)
            b = 180 + (3 * (x + y)) % 60
            rows += bytes((r, g, b))

    def chunk(tag, data):
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    header = struct.pack(">IIBBB", width, height, 8, 2, 0)  # color type 2 = RGB
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def build_demo_model(photo_bytes, portrait_bytes, square_bytes):
    """The seeded demo doubles as the schema reference: it exercises every block
    type, including strip/gallery/box/list/video/anchor and anchored nav."""
    stamp = store.iso_now()
    header = {
        "title": "Demo Site",
        "subtitle": "A fictional site seeded by builder.py",
        "logo_asset": None,
        "buttons": [
            {"label": "Home", "to": "home"},
            {"label": "About", "to": "about"},
            {"label": "Pricing", "to": "about", "anchor": "pricing"},
            {"label": "Email", "url": "mailto:demo@example.com"},
            {"label": "Gear", "url": "https://example.com/gear", "newtab": True},
        ],
    }
    home = {
        "key": "home",
        "title": "Home",
        "header_override": None,
        "footer_override": None,
        "blocks": [
            {"type": "heading", "text": "Welcome to the Demo Site", "level": 1},
            {"type": "strip", "bg": "#173f5f",
             "text": "*Full-bleed:* this band ignores the content column and spans the whole viewport.",
             "align": "center", "height": "medium"},
            {"type": "paragraph",
             "text": ("This whole site lives in **one JSON file**. The editor writes markdown-lite: "
                      "*emphasis*, **strong**, [About](to:about) internal links and "
                      "[the external site](https://example.com) external links.")},
            {"type": "image", "asset": "demo-photo.png", "alt": "Wide gradient demo photo",
             "width": "wide", "align": "center",
             "caption": "A **generated** gradient, written to site/assets by the seed script."},
            {"type": "button", "label": "Go to About", "style": "pill", "to": "about"},
            {"type": "image_button", "asset": "demo-portrait.png", "alt": "Portrait thumbnail",
             "label": "Albums", "to": "about", "width": "medium", "shape": "rounded"},
            {"type": "divider"},
            {"type": "quote", "text": "One renderer, two destinations: preview and disk.",
             "attribution": "builder.py"},
            {"type": "box", "variant": "soft", "title": "Why one renderer?",
             "lines": ["Preview and export **share one code path**.",
                       "What you see at *localhost:8000* is exactly what lands on disk.",
                       "Panels like this one stay inside the reading column."]},
            {"type": "divider"},
            {"type": "custom_html",
             "html": ('<div class="demo-grid"><div class="demo-cell">Custom HTML is injected verbatim.</div>'
                      '<div class="demo-cell">Its CSS comes from the same model.</div></div>'),
             "css": (".demo-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}"
                     ".demo-cell{border:2px dashed var(--accent);padding:14px;background:var(--bg)}")},
        ],
    }
    about = {
        "key": "about",
        "title": "About",
        "header_override": None,
        "footer_override": {
            "text": "The About page keeps only its own two links.",
            "buttons": [{"label": "Home", "to": "home"}, {"label": "About", "to": "about"}],
        },
        "blocks": [
            {"type": "heading", "text": "About the Demo", "level": 2},
            {"type": "paragraph",
             "text": ("The header, footer and *buttons* above were inherited from the site header "
                      "(header_override is null). Back to [Home](to:home). And here is a deliberately "
                      "dead link: [Old Catalog](to:old-catalog) shows what a missing key looks like.")},
            {"type": "contact_card",
             "lines": [{"label": "Email", "value": "demo@example.com", "url": "mailto:demo@example.com"},
                       {"label": "Phone", "value": "+1 555 0134", "url": None}]},
            {"type": "anchor", "name": "pricing"},
            {"type": "heading", "text": "Pricing (fictional)", "level": 3},
            {"type": "list", "ordered": True,
             "items": ["**Starter** - 9 credits/mo", "Pro - 19 credits/mo", "Studio - 29 credits/mo"]},
            {"type": "gallery",
             "assets": ["demo-photo.png", "demo-portrait.png", "demo-square.png"],
             "columns": 3,
             "caption": "Three **generated** gradients: wide, *portrait* and square."},
            {"type": "video",
             "url": "https://www.youtube.com/watch?v=eXrd5sNdacA",
             "title": "NASA's First-Ever Tech Expo and Air Show (real embed)"},
            {"type": "list", "ordered": False,
             "items": ["Bad values become **visible chips**, never crashes",
                       "Unknown block types chip too",
                       "*Every* text field goes through html.escape first"]},
            {"type": "social_links",
             "items": [{"network": "GitHub", "url": "https://github.com/demo-org", "label": None},
                       {"network": "Mastodon", "url": "https://mastodon.social/@demo", "label": "Mastodon"}]},
        ],
    }
    return {
        "meta": {"name": "Demo Site", "language": "en"},
        "theme": {"accent": "#2b59c6", "background": "#f7f6f3", "text": "#1d2430",
                  "font": "serif", "content_width": 760},
        "header": header,
        "footer": {"text": "Made with builder.py -- preview and export share one renderer.",
                   "buttons": [
                       {"label": "Home", "to": "home"},
                       {"label": "About", "to": "about"},
                       {"label": "Email", "url": "mailto:demo@example.com"},
                       {"label": "Gear", "url": "https://example.com/gear", "newtab": True},
                   ]},
        "pages": [home, about],
        "designs": [
            {"name": "Starter strip",
             "blocks": [{"type": "strip", "bg": "#173f5f", "text": "New **tagline** band",
                        "align": "center", "height": "low"},
                        {"type": "box", "variant": "outline", "title": "Draft callout",
                         "lines": ["UI-managed catalogue entry; never rendered by the server."]}]},
        ],
        "assets": {"demo-photo.png": {"uploaded": stamp, "bytes": len(photo_bytes)},
                   "demo-portrait.png": {"uploaded": stamp, "bytes": len(portrait_bytes)},
                   "demo-square.png": {"uploaded": stamp, "bytes": len(square_bytes)}},
    }


def build_blank_model():
    """What a NEW site starts as: one empty home page plus the site header and
    footer, nothing else. v1-shaped on purpose -- the loader migrates it like
    every other hand-written model, so ids/props come from one place."""
    return {
        "meta": {"name": "My Site", "language": "en"},
        "theme": {"accent": "#2b59c6", "background": "#f7f6f3", "text": "#1d2430",
                  "font": "sans", "content_width": 720},
        "header": {"title": "My Site", "subtitle": None, "logo_asset": None,
                   "buttons": [{"label": "Home", "to": "home"}]},
        "footer": {"text": None, "buttons": []},
        "pages": [{"key": "home", "title": "Home",
                   "header_override": None, "footer_override": None,
                   "blocks": []}],
        "assets": {},
    }


def ensure_seed():
    """On first run (no site/project.json) write the blank starter site."""
    if paths.PROJECT_PATH.is_file():
        return
    paths.SITE.mkdir(parents=True, exist_ok=True)
    paths.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    store.save_model(build_blank_model())