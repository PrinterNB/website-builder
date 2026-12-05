"""project.json load/save: mtime-cached loads, atomic saves, one lock,
a version token (CAS) and a small server-side history.

The cache is keyed on (st_mtime_ns, st_size) and re-stats on every load, so an
external rewrite (another editor, a test fixture swap) is always seen. A cached
model object is shared between callers: mutate-then-save paths (upload) are
fine because save_model() invalidates the cache.

Concurrency: every successful save bumps site/.rev. POST /api/project carries
the rev the client loaded; a mismatch raises Conflict (the route answers 409
with the current model) instead of silently clobbering another tab. Before
each bump the previous file is snapshotted into site/.history (last 20).
"""

import json
import os
import shutil
import threading
from datetime import datetime, timezone

from . import migrate, paths

HISTORY_KEEP = 20


class Conflict(Exception):
    def __init__(self, current, model):
        super().__init__("project changed on disk (rev %s)" % current)
        self.current = current
        self.model = model

# shared by save_model / handle_upload so an upload and a save can't interleave
LOCK = threading.RLock()

_CACHE_KEY = None
_CACHE_MODEL = None


def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def invalidate_cache():
    global _CACHE_KEY, _CACHE_MODEL
    _CACHE_KEY = None
    _CACHE_MODEL = None


def load_model():
    global _CACHE_KEY, _CACHE_MODEL
    try:
        st = paths.PROJECT_PATH.stat()
    except OSError:
        invalidate_cache()
        return None
    key = (st.st_mtime_ns, st.st_size)
    if key == _CACHE_KEY:
        return _CACHE_MODEL
    try:
        with paths.PROJECT_PATH.open("r", encoding="utf-8") as fh:
            model = json.load(fh)
    except (OSError, ValueError):
        invalidate_cache()
        return None
    # migrate IN MEMORY only; the file is rewritten on the next save
    model = migrate.migrate_model(model)
    _CACHE_KEY, _CACHE_MODEL = key, model
    return model


def rev_path():
    return paths.SITE / ".rev"


def history_dir():
    return paths.SITE / ".history"


def read_rev():
    try:
        return int(rev_path().read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def _snapshot_previous():
    """Copy the about-to-be-replaced project.json into .history (keep 20)."""
    if not paths.PROJECT_PATH.is_file():
        return
    rev = read_rev()
    hdir = history_dir()
    hdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(paths.PROJECT_PATH), str(hdir / ("project.%d.json" % rev)))
    manifest = hdir / "manifest.json"
    entries = []
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            entries = []
    except (OSError, ValueError):
        entries = []
    entries.append({"rev": rev, "saved_at": iso_now()})
    entries = entries[-HISTORY_KEEP:]
    manifest.write_text(json.dumps(entries), encoding="utf-8")
    # prune snapshot files that fell out of the manifest window
    keep = {"project.%d.json" % e["rev"] for e in entries if isinstance(e, dict)}
    for f in hdir.glob("project.*.json"):
        if f.name not in keep:
            f.unlink(missing_ok=True)


def history():
    """[{rev, saved_at}] newest last -- what GET /api/history serves."""
    try:
        entries = json.loads((history_dir() / "manifest.json").read_text(encoding="utf-8"))
        return entries if isinstance(entries, list) else []
    except (OSError, ValueError):
        return []


def history_model(rev):
    """The model stored at `rev`, or None."""
    try:
        with open(str(history_dir() / ("project.%d.json" % int(rev))), "r", encoding="utf-8") as fh:
            return migrate.migrate_model(json.load(fh))
    except (OSError, ValueError, TypeError):
        return None


def save_model(model, expect_rev=None):
    """Atomic save: tmp file in the SAME dir + os.replace, serialized by LOCK.

    expect_rev: when not None, the save is refused with Conflict unless the
    on-disk rev still matches (two-tab safety). Snapshots the previous file
    into .history, then bumps the rev. Returns the new rev."""
    with LOCK:
        current = read_rev()
        if expect_rev is not None:
            try:
                expect_rev = int(expect_rev)
            except (TypeError, ValueError):
                expect_rev = None
            if expect_rev is not None and expect_rev != current:
                raise Conflict(current=current, model=load_model())
        paths.SITE.mkdir(parents=True, exist_ok=True)
        _snapshot_previous()
        tmp = paths.SITE / ("project.json.%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp), str(paths.PROJECT_PATH))
        rev_path().write_text(str(current + 1), encoding="utf-8")
        invalidate_cache()
        return current + 1