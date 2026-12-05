"""Filesystem locations, resolved relative to this package's parent directory
so `python3 builder.py` works from anywhere.

Every module reads these as `paths.X` AT CALL TIME (never `from .paths import X`
for the relocatable ones) so tests -- and the `--site` flag -- can swap the whole
layout by patching this module.

`configure(site_dir)` is the supported way to relocate: it mutates the module
attributes in place (SITE / ASSETS_DIR / PROJECT_PATH / HISTORY / EXPORT_DIR)
and leaves HERE and UI_DIR alone, because ui/ ships inside the package and is
never relocated. `--site DIR` and WXB_SITE both land here.
"""

from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # repo root (builder.py's directory)
SITE = HERE / "site"
ASSETS_DIR = SITE / "assets"
PROJECT_PATH = SITE / "project.json"
HISTORY = SITE / ".history"
UI_DIR = HERE / "ui"
EXPORT_DIR = HERE / "export"

HOST, PORT = "127.0.0.1", 8000

# The attributes configure() owns. UI_DIR is deliberately absent: the editor
# ships with the package, so a relocated site still serves the same ui/.
RELOCATABLE = ("SITE", "ASSETS_DIR", "PROJECT_PATH", "HISTORY", "EXPORT_DIR")


def configure(site_dir, export_dir=None):
    """Point the whole relocatable layout at `site_dir`.

    site/  -> site_dir            (project.json + assets/ + .history)
    export/-> export_dir, or <site_dir's parent>/export when not given

    Returns the new SITE. Callers that hold a cached model must invalidate it;
    this does that for you (store is imported lazily: store imports paths)."""
    global SITE, ASSETS_DIR, PROJECT_PATH, HISTORY, EXPORT_DIR
    site = Path(site_dir).expanduser()
    SITE = site
    ASSETS_DIR = site / "assets"
    PROJECT_PATH = site / "project.json"
    HISTORY = site / ".history"
    EXPORT_DIR = Path(export_dir).expanduser() if export_dir else site.parent / "export"
    from . import store
    store.invalidate_cache()
    return SITE


def site_prev_dirs():
    """The previous-generation directories a bundle import left behind --
    "<site name>.prev.<ts>" siblings of SITE -- NEWEST FIRST, so a caller that
    keeps [0] and prunes the rest keeps the most recent generation."""
    if not SITE.parent.is_dir():
        return []
    prefix = SITE.name + ".prev."
    # sorted by NAME, not mtime: the timestamp is in the name, and a
    # same-second collision suffix ("...prev.<ts>.1") sorts after the one it
    # collided with, which is exactly the order they were created in.
    return sorted((p for p in SITE.parent.iterdir()
                   if p.is_dir() and p.name.startswith(prefix)),
                  key=lambda p: p.name, reverse=True)


def current():
    """{attr: value} snapshot of the relocatable paths -- what tests swap."""
    return {name: globals()[name] for name in RELOCATABLE}