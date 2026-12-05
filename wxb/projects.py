"""Multi-project support: the recent list and switching the running server
to another site folder.

The editor is one site per process -- wxb.paths is module state -- so
"switching projects" means paths.configure(new_site) + seed-on-first-run +
cache invalidation, after which the client simply reloads.

The native folder picker is macOS's osascript ("choose folder"): the browser
cannot open a Finder window for a localhost server, but a local subprocess
can. Everywhere else (or if osascript is unavailable) pick_folder() reports
that and the UI falls back to typing a path.
"""

import json
import subprocess
from pathlib import Path

from . import paths, seed

RECENT_PATH = Path.home() / ".wxb" / "recent.json"   # user-level, not per-site
MAX_RECENT = 12
PICK_TIMEOUT = 300        # seconds a human may leave the Finder dialog open

_CHOOSE_FOLDER = (
    'POSIX path of (choose folder with prompt "Choose your website project folder")'
)


def _read_recent():
    try:
        data = json.loads(RECENT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict):
        return []
    rows = data.get("recent")
    return [str(x) for x in rows if isinstance(x, str) and x][:MAX_RECENT] \
        if isinstance(rows, list) else []


def add_recent(path=None):
    """Record `path` (default: the current site) as most-recent. Never raises:
    the recent list is a convenience, not a reason to fail an open."""
    p = str(Path(path if path is not None else paths.SITE).expanduser())
    recent = [x for x in _read_recent() if x != p]
    recent.insert(0, p)
    recent = recent[:MAX_RECENT]
    try:
        RECENT_PATH.parent.mkdir(parents=True, exist_ok=True)
        RECENT_PATH.write_text(json.dumps({"recent": recent}, indent=1) + "\n",
                               encoding="utf-8")
    except OSError:
        pass
    return recent


def recent():
    """Current site first, then the recorded history without duplicates."""
    out = []
    cur = str(paths.SITE)
    for x in [cur] + _read_recent():
        if x not in out:
            out.append(x)
    return out[:MAX_RECENT]


def pick_folder():
    """Open the native macOS folder picker. Returns (path, error):
    ("...", None) on success; (None, None) when the user cancelled;
    (None, "...") when the picker cannot run (non-macOS) or times out.
    Blocks the calling thread until the dialog closes."""
    try:
        proc = subprocess.run(["osascript", "-e", _CHOOSE_FOLDER],
                              capture_output=True, text=True, timeout=PICK_TIMEOUT)
    except FileNotFoundError:
        return None, "the Finder picker needs macOS — type a path instead"
    except subprocess.TimeoutExpired:
        return None, "folder picker timed out — open it again when ready"
    if proc.returncode != 0:
        return None, None            # exit 1 + "User canceled" = Cancel button
    p = proc.stdout.strip()
    return (p, None) if p else (None, "folder picker returned nothing")


def open_project(raw):
    """Switch THIS process to the folder `raw`, seeding it on first run
    (same behavior as `python3 builder.py --site DIR`). Returns (ok, detail):
    on success detail is the new site path; on failure detail is an error
    message. Absolute paths only — the picker and the manual field both
    produce absolute paths."""
    if not isinstance(raw, str) or not raw.strip():
        return False, "no path given"
    site = Path(raw.strip()).expanduser()
    if not site.is_absolute():
        return False, "path must be absolute — use the picker or type a full path"
    if site.exists() and not site.is_dir():
        return False, "%s is not a directory" % site
    try:
        site.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return False, "cannot use %s: %s" % (site, e)
    if not site.is_dir():
        return False, "%s is not a directory" % site
    paths.configure(str(site))       # also invalidates the store cache
    seed.ensure_seed()               # first run in an empty folder -> demo
    add_recent(site)
    return True, str(paths.SITE)