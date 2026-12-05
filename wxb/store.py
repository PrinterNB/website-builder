"""project.json load/save: mtime-cached loads, atomic saves, one lock.

The cache is keyed on (st_mtime_ns, st_size) and re-stats on every load, so an
external rewrite (another editor, a test fixture swap) is always seen. A cached
model object is shared between callers: mutate-then-save paths (upload) are
fine because save_model() invalidates the cache.
"""

import json
import os
import threading
from datetime import datetime, timezone

from . import migrate, paths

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


def save_model(model):
    """Atomic save: tmp file in the SAME dir + os.replace. Serialized by LOCK."""
    with LOCK:
        paths.SITE.mkdir(parents=True, exist_ok=True)
        tmp = paths.SITE / ("project.json.%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(str(tmp), str(paths.PROJECT_PATH))
        invalidate_cache()