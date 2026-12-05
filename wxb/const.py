"""Regexes and frozen constants shared across the app."""

import re

PAGE_KEY_RE = re.compile(r"\A[a-z][a-z0-9-]{0,31}\Z")
SLUG_RE = re.compile(r"\A[a-z][a-z0-9-]{0,31}\Z")   # page.slug (ui/js/dom.js SLUG_RE)
FIELD_KEY_RE = re.compile(r"\A[a-z][a-z0-9_-]{0,31}\Z")   # form/collection field keys
ASSET_NAME_RE = re.compile(r"\A[A-Za-z0-9._-]{1,64}\Z")   # upload endpoint
ASSET_KEY_RE = re.compile(r"\A[A-Za-z0-9._-]+\Z")         # project.json assets keys
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]*)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
EM_RE = re.compile(r"\*([^*]+?)\*")
SCHEME_RE = re.compile(r"\A([A-Za-z][A-Za-z0-9+.-]*):")
HEXCOLOR_RE = re.compile(r"\A#[0-9a-fA-F]{6}\Z")
HEXCOLOR3_RE = re.compile(r"\A#([0-9a-fA-F]{3})\Z")
EXPORT_REL_RE = re.compile(r"\A[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*\Z")


def export_rel_ok(name):
    """True if `name` is a safe relative export path.

    EXPORT_REL_RE alone is not enough: its segment charset includes ".", so
    ".." passes the regex. A segment equal to ".." (or "." ) is a traversal
    attempt -- reject it here, like resolve_ui_path does."""
    if not EXPORT_REL_RE.match(name):
        return False
    return all(seg not in ("..", ".") for seg in name.split("/"))
IMG_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
YT_ID_RE = re.compile(r"\A[A-Za-z0-9_-]{11}\Z")
YT_PATH_RE = re.compile(r"\A/(?:embed|shorts|v|live)/([A-Za-z0-9_-]{11})\Z")
VIMEO_PATH_RE = re.compile(r"\A/video/(\d{2,20})\Z")
MAX_UPLOAD = 25 * 1024 * 1024

FORM_MODES = ("netlify", "endpoint", "mailto")     # the form block's delivery
FORM_METHODS = ("post", "get")

FONTS = {
    "sans": 'system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif',
    "serif": 'Georgia, Cambria, "Times New Roman", Times, serif',
    "mono": 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace',
}
FONT_DEFAULT = "sans"
WIDTH_PCT = {"small": "33%", "medium": "60%", "wide": "85%", "full": "100%"}
COLOR_FALLBACK = {"accent": "#2b59c6", "background": "#f7f6f3", "text": "#1d2430"}