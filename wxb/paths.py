"""Filesystem locations, resolved relative to this package's parent directory
so `python3 builder.py` works from anywhere.

Every module reads these as `paths.X` AT CALL TIME (never `from .paths import X`
for the relocatable ones) so tests -- and later the `--site` flag -- can swap
the whole layout by patching this module.
"""

from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # repo root (builder.py's directory)
SITE = HERE / "site"
ASSETS_DIR = SITE / "assets"
PROJECT_PATH = SITE / "project.json"
UI_DIR = HERE / "ui"
EXPORT_DIR = HERE / "export"

HOST, PORT = "127.0.0.1", 8000