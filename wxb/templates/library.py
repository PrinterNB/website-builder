"""The preset/template data emitted by GET /api/schema."""

# Add-Sections presets (v2 node trees; ids minted client-side at insert).
PRESETS = [
    {"id": "welcome", "name": "Welcome", "icon": "welcome",
     "blurb": "heading + intro + button",
     "blocks": [
         {"type": "heading", "props": {"text": "Welcome", "level": 1}},
         {"type": "paragraph", "props": {"text": "A short intro paragraph. Supports **bold** and *italic*."}},
         {"type": "button", "props": {"label": "Get started", "style": "pill", "to": "home"}},
     ]},
    {"id": "about", "name": "About Me", "icon": "about",
     "blurb": "heading + paragraph + image",
     "blocks": [
         {"type": "heading", "props": {"text": "About me", "level": 2}},
         {"type": "paragraph", "props": {"text": "Who I am and what I make."}},
         {"type": "image", "props": {"asset": "", "alt": "Portrait", "width": "medium",
                                     "align": "left", "caption": ""}},
     ]},
    {"id": "features", "name": "Features", "icon": "features",
     "blurb": "heading + list + box",
     "blocks": [
         {"type": "heading", "props": {"text": "Features", "level": 2}},
         {"type": "list", "props": {"ordered": False, "items": ["Fast", "Simple", "Ownable"]}},
         {"type": "box", "props": {"variant": "soft", "title": "Note",
                                   "lines": ["Everything lives in one file."]}},
     ]},
    {"id": "pricing", "name": "Pricing", "icon": "pricing",
     "blurb": "heading + list + button",
     "blocks": [
         {"type": "heading", "props": {"text": "Pricing", "level": 2}},
         {"type": "list", "props": {"ordered": False, "items": ["Starter — free", "Pro — paid"]}},
         {"type": "button", "props": {"label": "Choose a plan", "style": "pill", "to": "home"}},
     ]},
    {"id": "promo", "name": "Promo strip", "icon": "promo",
     "blurb": "strip + heading + button",
     "blocks": [
         {"type": "strip", "props": {"bg": "#e2e8e4",
                                     "text": "New drop out this week — **limited**",
                                     "align": "center", "height": "medium"}},
         {"type": "heading", "props": {"text": "New drop", "level": 2}},
         {"type": "button", "props": {"label": "See it", "style": "pill", "to": "home"}},
     ]},
    {"id": "gallery", "name": "Photo gallery", "icon": "gallery",
     "blurb": "heading + gallery",
     "blocks": [
         {"type": "heading", "props": {"text": "Gallery", "level": 2}},
         {"type": "gallery", "props": {"assets": [], "columns": 3, "caption": ""}},
     ]},
    {"id": "contact", "name": "Contact", "icon": "contact",
     "blurb": "contact card + social links",
     "blocks": [
         {"type": "contact_card", "props": {"lines": [{"label": "Email", "value": "me@example.com",
                                                       "url": ""}]}},
         {"type": "social_links", "props": {"items": [{"network": "Mastodon", "url": "https://",
                                                       "label": "Mastodon"}]}},
     ]},
]

# Full-page templates (Phase 4): whole-page v2 node trees the client can lay
# down over a new page. Same shape as PRESETS blocks -- ids minted client-side
# at insert. "blank" is the empty starting point.
FULL_PAGE_TEMPLATES = [
    {"id": "landing", "name": "Landing", "group": "Full page",
     "blocks": [
         {"type": "strip", "props": {"bg": "#e2e8e4",
                                     "text": "Welcome — **limited time**",
                                     "align": "center", "height": "medium"}},
         {"type": "heading", "props": {"text": "Your headline here", "level": 1}},
         {"type": "paragraph", "props": {"text": "One or two sentences about what you offer."}},
         {"type": "button", "props": {"label": "Get started", "style": "pill", "to": "home"}},
     ]},
    {"id": "article", "name": "Article", "group": "Full page",
     "blocks": [
         {"type": "heading", "props": {"text": "Article title", "level": 1}},
         {"type": "paragraph", "props": {"text": "The opening paragraph."}},
         {"type": "quote", "props": {"text": "A line worth quoting.",
                                     "attribution": "Someone"}},
     ]},
    {"id": "blank", "name": "Blank", "group": "Full page",
     "blocks": []},
]

# One-click theme bundles (Site Design panel).
THEME_PRESETS = [
    {"id": "paper", "name": "Paper",
     "theme": {"accent": "#4f8b7e", "background": "#f9f9f7", "text": "#1b1e20",
               "font": "sans", "content_width": 760}},
    {"id": "ink", "name": "Ink",
     "theme": {"accent": "#3b5a8c", "background": "#fbfbfa", "text": "#14161a",
               "font": "serif", "content_width": 700}},
    {"id": "terracotta", "name": "Terracotta",
     "theme": {"accent": "#b4543b", "background": "#f7f1e8", "text": "#2a211c",
               "font": "serif", "content_width": 720}},
    {"id": "forest", "name": "Forest",
     "theme": {"accent": "#3f6f4e", "background": "#f2f4ef", "text": "#18241c",
               "font": "sans", "content_width": 800}},
    {"id": "slate", "name": "Slate",
     "theme": {"accent": "#6b7f92", "background": "#23262b", "text": "#eceef1",
               "font": "sans", "content_width": 820}},
]

# Accent swatches for the design panel.
SWATCHES = [
    {"color": "#4f8b7e", "name": "pine (default)"},
    {"color": "#5b8dbd", "name": "blue"},
    {"color": "#b0566e", "name": "rose"},
    {"color": "#c19a55", "name": "amber"},
    {"color": "#556b4f", "name": "moss"},
    {"color": "#7a6f8f", "name": "violet"},
]