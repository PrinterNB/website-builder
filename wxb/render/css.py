"""Generated theme CSS + the colour helpers gen_css and the block renderers share."""

from .. import const


def css_color(value, kind):
    v = str(value or "")
    if const.HEXCOLOR_RE.match(v):
        return v
    m3 = const.HEXCOLOR3_RE.match(v)
    if m3:  # the UI accepts #abc shorthand; expand to #aabbcc
        return "#" + "".join(c * 2 for c in m3.group(1))
    return const.COLOR_FALLBACK[kind]


def hex_ok(value):
    """True only for real #rgb / #rrggbb hexes (css_color's fallback is for
    rendering; validation and callers need to know whether the value was valid)."""
    v = str(value or "")
    return bool(const.HEXCOLOR_RE.match(v) or const.HEXCOLOR3_RE.match(v))


def rgba_of(hex_value, alpha):
    """#rrggbb -> rgba(r,g,b,alpha). Only ever called on css_color() output."""
    return "rgba(%d,%d,%d,%g)" % (int(hex_value[1:3], 16), int(hex_value[3:5], 16),
                                  int(hex_value[5:7], 16), alpha)


def mix_hex(first, second, weight):
    """Blend two #rrggbb hexes; weight = fraction of `first` (clamped 0..1)."""
    w = max(0.0, min(1.0, float(weight)))

    def chan(i, j):
        return int(round(i * w + j * (1.0 - w)))

    return "#%02x%02x%02x" % (chan(int(first[1:3], 16), int(second[1:3], 16)),
                              chan(int(first[3:5], 16), int(second[3:5], 16)),
                              chan(int(first[5:7], 16), int(second[5:7], 16)))


def theme_colors(model):
    th = model.get("theme") if isinstance(model.get("theme"), dict) else {}
    return css_color(th.get("accent"), "accent"), css_color(th.get("background"), "background")


def strip_tint(model):
    """Fallback strip bg: a light tint of the theme accent over the page bg."""
    accent, page_bg = theme_colors(model)
    return mix_hex(accent, page_bg, 0.18)


def css_content_width(value):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = 720
    return max(480, min(1100, n))


def css_font(value):
    return const.FONTS.get(str(value or ""), const.FONTS[const.FONT_DEFAULT])


import re as _re

_CONTAINER_TYPES = ("section", "container", "columns", "column")
_OVERRIDE_ID_RE = _re.compile(r"\A[A-Za-z0-9_-]+\Z")
_MAX_WALK_DEPTH = 24


def _scan_model(model):
    """Walk every page's block tree: which container types are used, and the
    per-breakpoint align overrides to emit as generated classes (plan 7.4).
    Values pass a strict whitelist -- nothing else from the model can reach
    the stylesheet."""
    uses = set()
    tablet, mobile = [], []

    def walk(nodes, depth):
        if not isinstance(nodes, list) or depth > _MAX_WALK_DEPTH:
            return
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if n.get("type") in _CONTAINER_TYPES:
                uses.add(n.get("type"))
            nid, style = n.get("id"), n.get("style")
            if isinstance(nid, str) and _OVERRIDE_ID_RE.match(nid) and isinstance(style, dict):
                for bp, store in (("tablet", tablet), ("mobile", mobile)):
                    ov = style.get(bp)
                    if isinstance(ov, dict) and ov.get("align") in ("left", "center", "right"):
                        a = ov["align"]
                        store.append(".wb-%s__%s-align-%s{text-align:%s}" % (nid, bp, a, a))
            walk(n.get("children"), depth + 1)

    for pg in model.get("pages", []):
        if isinstance(pg, dict):
            walk(pg.get("blocks"), 0)
    return uses, tablet, mobile


# Block types whose stylesheet rules are emitted ONLY when the model actually
# uses them (same idea as the containers above): a site without a form must not
# pay for form CSS, and style.css stays byte-stable for existing fixtures.
_FEATURE_TYPES = ("form", "collection_list", "collection_item")

_FEATURE_CSS = {
    "form": [
        ".wb-form{margin:1.2em 0;max-width:34em}",
        ".wb-form-field{margin:0 0 .9em}",
        ".wb-form-label{display:block;font-weight:600;font-size:.95em;margin-bottom:.25em}",
        ".wb-form-input{display:block;width:100%;padding:9px 11px;font:inherit;color:inherit"
        ";background:#fff;border:1px solid #b9bfc9;border-radius:6px}",
        ".wb-form-input:focus{outline:2px solid var(--accent);outline-offset:1px}",
        ".wb-form-textarea{resize:vertical;min-height:7em}",
        ".wb-form-check{display:flex;align-items:center;gap:.5em;font-weight:400}",
        ".wb-form-check .wb-form-input{display:inline-block;width:auto}",
        ".wb-form-submit{margin-top:.4em;border:0;cursor:pointer}",
    ],
    "collection_list": [
        ".wb-coll{margin:1.2em 0}",
        ".wb-coll-item{display:block;text-decoration:none;margin:0 0 .8em;"
        "padding:12px 14px;border:1px solid rgba(0,0,0,.12);border-radius:8px}",
        ".wb-coll-item:hover{border-color:var(--accent)}",
        ".wb-coll-grid{display:grid;gap:12px;grid-template-columns:repeat(2,1fr)}",
        ".wb-coll-title{display:block;font-weight:600}",
        ".wb-coll-meta{display:block;font-size:.85em;opacity:.8;margin-top:.2em}",
        ".wb-coll-date{margin-right:.6em}",
        ".wb-coll-tags{display:inline-flex;flex-wrap:wrap;gap:6px}",
        ".wb-coll-tag{border:1px solid rgba(0,0,0,.18);border-radius:999px;"
        "padding:1px 8px}",
        ".wb-coll-pager{display:flex;justify-content:space-between;gap:12px;"
        "margin-top:1em}",
    ],
    "collection_item": [
        ".wb-coll-item-page{margin:1.2em 0}",
        ".wb-coll-hero{display:block;width:100%;max-height:420px;object-fit:cover;"
        "border-radius:10px;margin-bottom:1em}",
        ".wb-coll-body{margin-top:.8em}",
    ],
}


def _scan_features(model):
    """Which optional-CSS block types the model uses. Walks page block trees
    only -- designs are never rendered, so their blocks cannot need CSS."""
    found = set()

    def walk(nodes, depth):
        if not isinstance(nodes, list) or depth > _MAX_WALK_DEPTH:
            return
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if n.get("type") in _FEATURE_TYPES:
                found.add(n.get("type"))
            walk(n.get("children"), depth + 1)

    for pg in model.get("pages", []):
        if isinstance(pg, dict):
            walk(pg.get("blocks"), 0)
    return found


_CONTAINER_CSS = [
    ".wb-section{padding:30px 22px;margin:1.4em 0}",
    ".wb-container{margin:0 auto}",
    ".wb-container-small{max-width:33%}.wb-container-medium{max-width:60%}"
    ".wb-container-wide{max-width:85%}.wb-container-full{max-width:100%}",
    ".wb-con-align-left{margin-left:0;margin-right:auto}"
    ".wb-con-align-center{margin-left:auto;margin-right:auto}"
    ".wb-con-align-right{margin-left:auto;margin-right:0}",
    ".wb-columns{display:grid}",
    ".wb-columns-2{grid-template-columns:repeat(2,1fr)}"
    ".wb-columns-3{grid-template-columns:repeat(3,1fr)}"
    ".wb-columns-4{grid-template-columns:repeat(4,1fr)}",
    ".wb-column{min-width:0;display:flex;flex-direction:column}",
    ".wb-col-align-top{justify-content:flex-start}"
    ".wb-col-align-middle{justify-content:center}"
    ".wb-col-align-bottom{justify-content:flex-end}",
    ".wb-col-text-left{text-align:left}.wb-col-text-center{text-align:center}"
    ".wb-col-text-right{text-align:right}",
    ".wb-anchor-target{display:block}",
]


def gen_css(model):
    """Generated theme CSS. Byte-identical for /preview/style.css and export/style.css."""
    th = model.get("theme") if isinstance(model.get("theme"), dict) else {}
    accent = css_color(th.get("accent"), "accent")
    bg = css_color(th.get("background"), "background")
    text = css_color(th.get("text"), "text")
    cw = css_content_width(th.get("content_width"))
    stack = css_font(th.get("font"))
    parts = [
        ":root{--accent:%s;--bg:%s;--text:%s;--content:%dpx;--stack:%s}" % (accent, bg, text, cw, stack),
        "*{box-sizing:border-box}",
        "body{margin:0;background:var(--bg);color:var(--text);font-family:var(--stack);font-size:17px;line-height:1.6}",
        ".site-header{max-width:var(--content);margin:0 auto;padding:26px 20px 18px;text-align:center}",
        ".site-title{font-size:27px;font-weight:700;line-height:1.25}",
        ".site-subtitle{font-size:16px;opacity:.75}",
        ".logo{display:block;margin:0 auto;max-width:180px}",
        ".header-buttons{display:flex;flex-wrap:wrap;justify-content:center;gap:10px;margin-top:12px}",
        ".footer-buttons{display:flex;flex-wrap:wrap;justify-content:center;gap:10px;margin-top:10px}",
        ".site-footer{max-width:var(--content);margin:0 auto;padding:18px 20px 24px;text-align:center}",
        ".footer-text{font-size:.9em;opacity:.85}",
        ".btn{display:inline-block;padding:9px 18px;font-weight:600;text-decoration:none;text-transform:none}",
        ".pill{border-radius:999px;background:var(--accent);color:%s}" % "#ffffff",
        ".box{border-radius:3px;background:var(--accent);color:#ffffff}",
        ".btn:hover{filter:brightness(1.12)}",
        ".content{max-width:var(--content);margin:0 auto;padding:34px 22px 46px}",
        "h1{font-size:1.9em;margin:.2em 0 .4em}h2{font-size:1.45em;margin:.3em 0 .4em}h3{font-size:1.15em;margin:.4em 0 .3em}",
        "p{margin:0 0 1em}main p{margin:.2em 0 1em}",
        "figure{margin:1em 0}",
        "img{max-width:100%;height:auto}",
        ".img-small{width:%s}.img-medium{width:%s}.img-wide{width:%s}.img-full{width:100%%}" % (const.WIDTH_PCT["small"], const.WIDTH_PCT["medium"], const.WIDTH_PCT["wide"], ),
        ".img-align-left img{margin:0 auto 0 0}.img-align-center img{margin:0 auto}.img-align-right img{margin:0 0 0 auto}",
        ".img-caption{font-size:.85em;opacity:.8}",
        ".img-button{display:block}.img-button img{display:inline-block;vertical-align:top}.shape-square{border-radius:0}.shape-rounded{border-radius:14px}",
        "hr{border:none;border-top:1px solid var(--accent);margin:1.6em 0}",
        "blockquote{margin:1em 0;padding:.4em 0 .4em 1em;border-left:3px solid var(--accent)}",
        ".attribution{font-size:.9em;opacity:.85}",
        ".contact-card{border:1px solid var(--accent);padding:14px 18px;margin:1em 0}",
        ".contact-line{margin:.2em 0}.contact-label{font-weight:600}",
        ".social-links{display:flex;flex-wrap:wrap;gap:14px;margin:1em 0}.social-link{text-decoration:none}",
        ".chip{font-family:%s;border:1px dashed %s;background:#fff3cd;color:#713d0d;padding:2px 6px}" % (const.FONTS["mono"], "#b4482c"),
        ".sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(1px 1px 1px 1px);clip-path:rect(0px 0px 0px 0px)}",
        ".strip{width:100vw;margin:1.4em 0;margin-left:calc(50% - 50vw);padding:18px 26px;text-align:center}",
        ".strip-low{padding:10px 26px}.strip-medium{padding:24px 26px}.strip-tall{padding:48px 26px}",
        ".align-left{text-align:left}.align-center{text-align:center}.align-right{text-align:right}",
        ".gallery-fig{margin:1em 0}.gallery{display:grid;gap:10px;margin:0}"
        ".gallery-2{grid-template-columns:repeat(2,1fr)}.gallery-3{grid-template-columns:repeat(3,1fr)}"
        ".gallery-4{grid-template-columns:repeat(4,1fr)}",
        ".gallery img{width:100%;aspect-ratio:3/2;object-fit:cover}"
        ".gallery-fig .gallery-caption{font-size:.85em;opacity:.8;margin-top:8px}",
        ".box-panel{border-radius:12px;padding:16px 18px;margin:1em 0}"
        ".box-outline{border:1.5px solid var(--accent)}.box-filled{background:var(--accent);color:var(--text)}",
        ".box-title{font-weight:700;margin:.15em 0 .5em}.box-line{margin:.2em 0 .7em}",
        ".list-plain{margin:.2em 0 1em;padding:0 0 0 1.4em}.list-ordered{margin:.2em 0 1em;padding:0 0 0 1.6em}"
        ".list-plain li,.list-ordered li{margin:.15em 0}",
        ".video-frame{position:relative;padding-top:56.25%;margin:1.2em 0}"
        ".video-iframe{position:absolute;top:0;left:0;width:100%;height:100%;border:0}",
        ".video-card{display:block;border:1.5px solid var(--accent);border-radius:10px;padding:14px 18px;margin:1em 0;text-decoration:none}"
        ".video-card:hover{filter:brightness(1.12)}",
        "@media (max-width:640px){.content{padding:22px 14px 34px}.site-header{padding:18px 12px 12px}"
        ".header-buttons{flex-direction:column;align-items:center;gap:6px}.footer-buttons{flex-direction:column;align-items:center;gap:6px}"
        ".gallery{grid-template-columns:1fr}.strip-low{padding:9px 16px}.strip-medium{padding:16px 16px}"
        ".strip-tall{padding:28px 16px}.box-panel{padding:13px 14px}.video-card{padding:11px 14px}.video-frame{margin:0.8em 0}}",
    ]
    # structural containers + responsive overrides: emitted ONLY when the model
    # actually uses them, so style.css stays byte-stable for simpler sites
    uses, tablet_over, mobile_over = _scan_model(model)
    features = _scan_features(model)
    for feature in _FEATURE_TYPES:          # tuple order: the CSS is deterministic
        if feature in features:
            parts.extend(_FEATURE_CSS[feature])
    if uses:
        parts.extend(_CONTAINER_CSS)
        parts.append("@media (max-width:768px){.wb-columns-3,.wb-columns-4{grid-template-columns:repeat(2,1fr)}}")
        parts.append("@media (max-width:480px){.wb-cols-stack{grid-template-columns:1fr}}")
    if tablet_over:
        parts.append("@media (max-width:768px){" + "".join(tablet_over) + "}")
    if mobile_over:
        parts.append("@media (max-width:480px){" + "".join(mobile_over) + "}")
    return "\n".join(parts) + "\n"