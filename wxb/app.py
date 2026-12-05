"""Application entry point: `python3 builder.py` -> wxb.app.main().

Flags (argparse; flagless behaviour is exactly what it has always been):

    --site DIR     run against another site folder (also WXB_SITE)
    --port N       listen on another port
    --no-browser   do not open a browser tab

`--site` is the whole "load/save project files for different sites" answer: a
site is a folder you can git init, back up and edit, and every relocatable path
in wxb.paths follows it.
"""

import argparse
import os
import webbrowser

from . import paths, seed
import wxb.blocks  # noqa: F401  (registers every block type at startup)
from .http.server import Handler, _threading_http_class


def parse_args(argv=None):
    """The CLI. Kept separate from main() so tests can assert on it without
    starting a server."""
    ap = argparse.ArgumentParser(
        prog="builder.py",
        description="A stdlib-only website builder. Runs an editor on localhost "
                    "and exports the site to plain HTML.")
    ap.add_argument("--site", default=os.environ.get("WXB_SITE") or None,
                    metavar="DIR",
                    help="site folder to run against (project.json + assets); "
                         "defaults to ./site, or $WXB_SITE")
    ap.add_argument("--port", type=int, default=None, metavar="N",
                    help="port to listen on (default 8000)")
    ap.add_argument("--no-browser", action="store_true",
                    help="do not open a browser tab")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.port is not None:
        if not 0 <= args.port <= 65535:
            raise SystemExit("--port must be 0-65535")
        paths.PORT = args.port
    if args.site:
        paths.configure(args.site)
    seed.ensure_seed()
    print("open http://localhost:%d" % paths.PORT)
    if args.site:
        print("site: %s" % paths.SITE)
    if not args.no_browser:
        webbrowser.open("http://localhost:%d/" % paths.PORT)
    srv_cls = _threading_http_class()
    srv = srv_cls((paths.HOST, paths.PORT), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()