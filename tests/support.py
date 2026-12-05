"""Shared test helpers for the website-builder suite.

This module is the ONE place the tests import application code from. Before the
Phase 0 module split it re-exported from the single-file `builder`; now it
re-exports from the wxb package -- test files never import app code directly.

Sandbox relocates every path in wxb.paths (SITE / ASSETS_DIR / PROJECT_PATH /
EXPORT_DIR) into a per-test temp directory, so the real site/ and export/ are
never read or written by a test run.
"""

import copy
import http.client
import json
import re
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

from wxb import const, paths
from wxb import upload as upload_mod
from wxb.export import build_export_map, do_export, make_zip, referenced_assets
from wxb.render import blocks as blocks_mod
from wxb.render.blocks import render_block
from wxb.render.css import gen_css
from wxb.render.page import render_page
from wxb.seed import build_demo_model, ensure_seed, make_png
from wxb import store
from wxb.store import invalidate_cache, load_model, save_model
from wxb.text import safe_url
from wxb.migrate import migrate_model, new_id
from wxb.registry.defaults import default_block
from wxb.registry.schema import build_schema
from wxb.registry.validate import validate_model
from wxb.http.server import Handler, _threading_http_class

TESTS_DIR = Path(__file__).resolve().parent
FIXTURES_DIR = TESTS_DIR / "fixtures"
FIXTURE_ASSETS_DIR = FIXTURES_DIR / "assets"
GOLDEN_DIR = TESTS_DIR / "golden"

# -- modules tests patch at the module level --------------------------------
paths_mod = paths        # SITE / ASSETS_DIR / PROJECT_PATH / EXPORT_DIR
blocks_mod = blocks_mod  # r_heading & friends (renderer patch target)
consts = const           # MAX_UPLOAD and friends

PATH_ATTRS = ("SITE", "ASSETS_DIR", "PROJECT_PATH", "HISTORY", "UI_DIR", "EXPORT_DIR")

FIXTURES = ("demo.json", "kitchen-sink.json")

# editor-only artifacts that must NEVER appear in exported bytes (Phase 2+ guard)
EDITOR_ARTIFACTS = (b"data-wb=", b"contenteditable", b"editor.css",
                    b"editor-runtime", b"wb:")


def fixture_path(name):
    return FIXTURES_DIR / name


_MIGRATED_CACHE = {}


def fixture_model(name):
    """The fixture as the server sees it: parsed, MIGRATED to v2, ids minted
    ONCE per process (a deep copy is handed out, so mutations never leak)."""
    if name not in _MIGRATED_CACHE:
        with open(str(FIXTURES_DIR / name), "r", encoding="utf-8") as fh:
            _MIGRATED_CACHE[name] = migrate_model(json.load(fh))
    return copy.deepcopy(_MIGRATED_CACHE[name])


def fixture_raw(name):
    """The fixture exactly as stored on disk (v1, unmigrated)."""
    with open(str(FIXTURES_DIR / name), "r", encoding="utf-8") as fh:
        return json.load(fh)


def install_fixture(root, name):
    """Populate <root>/site with fixture `name` -- the MIGRATED v2 model (same
    ids every call, so server output is comparable) + fixture assets."""
    site = Path(root) / "site"
    assets = site / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    (site / "project.json").write_text(json.dumps(fixture_model(name), indent=2,
                                                  ensure_ascii=False), encoding="utf-8")
    for f in sorted(FIXTURE_ASSETS_DIR.glob("*")):
        shutil.copy(str(f), str(assets / f.name))
    return site


def golden_path(relname):
    return GOLDEN_DIR / relname


def check_golden(test, relname, data):
    """Compare `data` (bytes) against tests/golden/<relname>.

    With WXB_UPDATE_GOLDEN=1 (or no golden yet) the file is (re)written instead
    of compared -- `python3 -m tests --update-golden` sets that for the run."""
    p = golden_path(relname)
    if os.environ.get("WXB_UPDATE_GOLDEN") == "1" or not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return True
    test.assertEqual(p.read_bytes(), data,
                     msg="golden drift: %s (rerun with --update-golden and "
                         "diff to review)" % relname)
    return False


class Sandbox(unittest.TestCase):
    """Relocates every path in wxb.paths into a temp dir for the duration of a test."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="wxb-test-")
        self._saved = {attr: getattr(paths, attr) for attr in PATH_ATTRS}
        site = Path(self._tmp) / "site"
        paths.SITE = site
        paths.ASSETS_DIR = site / "assets"
        paths.PROJECT_PATH = site / "project.json"
        paths.HISTORY = site / ".history"
        paths.EXPORT_DIR = Path(self._tmp) / "export"
        invalidate_cache()

    def tearDown(self):
        for attr, val in self._saved.items():
            setattr(paths, attr, val)
        invalidate_cache()
        shutil.rmtree(self._tmp, ignore_errors=True)

    @property
    def root(self):
        return Path(self._tmp)

    def install(self, name):
        install_fixture(self._tmp, name)


class ServerCase(Sandbox):
    """Sandbox plus a real server on 127.0.0.1:<ephemeral port>, one per class.

    The handler reads wxb.paths per request, so each test's sandbox is what the
    running server sees."""

    @classmethod
    def setUpClass(cls):
        cls.srv = _threading_http_class()(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join(timeout=5)

    _csrf_token = None

    @classmethod
    def csrf_token(cls):
        """The per-process token, scraped from the served editor page --
        exactly how the real client obtains it."""
        if cls._csrf_token is None:
            status, data, _ = cls._raw(cls, "GET", "/", None, None)
            m = re.search(rb'name="wxb-csrf" content="([0-9a-f]+)"', data)
            cls._csrf_token = m.group(1).decode("ascii") if m else ""
        return cls._csrf_token

    @staticmethod
    def _raw(cls, method, path, body, headers):
        conn = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            r = conn.getresponse()
            data = r.read()
            hdrs = {k.lower(): v for k, v in r.getheaders()}
            return r.status, data, hdrs
        finally:
            conn.close()

    def request(self, method, path, body=None, headers=None):
        """POSTs automatically carry the CSRF token (like the real client)."""
        headers = dict(headers or {})
        if method == "POST":
            lower = {k.lower() for k in headers}
            if "x-wxb-token" not in lower:
                headers["X-WXB-Token"] = self.csrf_token()
        status, data, _ = self._raw(self, method, path, body, headers)
        return status, data

    def get_full(self, path, headers=None):
        """(status, body, headers) -- for CSP/header assertions."""
        return self._raw(self, "GET", path, None, headers)

    def get(self, path, headers=None):
        return self.request("GET", path, headers=headers)

    def post(self, path, body=b"", headers=None):
        return self.request("POST", path, body=body, headers=headers)

    def post_no_csrf(self, path, body=b"", headers=None):
        """For the negative security tests: a mutating request WITHOUT token."""
        status, data, _ = self._raw(self, "POST", path, body, dict(headers or {}))
        return status, data