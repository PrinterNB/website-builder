"""Application entry point: `python3 builder.py` -> wxb.app.main()."""

import sys
import webbrowser

from . import paths, seed
import wxb.blocks  # noqa: F401  (registers every block type at startup)
from .http.server import Handler, _threading_http_class


def main():
    no_browser = "--no-browser" in sys.argv[1:]
    for bad in [a for a in sys.argv[1:] if a.startswith("--") and a != "--no-browser"]:
        raise SystemExit("unknown flag: %s" % bad)
    seed.ensure_seed()
    print("open http://localhost:%d" % paths.PORT)
    if not no_browser:
        webbrowser.open("http://localhost:%d/" % paths.PORT)
    srv_cls = _threading_http_class()
    srv = srv_cls((paths.HOST, paths.PORT), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()