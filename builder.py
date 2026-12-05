#!/usr/bin/env python3
# builder.py -- entry shim. The app lives in the wxb/ package.
#
#   python3 builder.py [--site DIR] [--port N] [--no-browser]
#
# Starts a ThreadingHTTPServer on 127.0.0.1:8000. Run it from anywhere: every
# path (site/, ui/, export/) is resolved relative to this file's directory,
# unless --site (or $WXB_SITE) relocates the site folder -- ui/ always stays
# with the package.
# Stdlib only; portable to Python 3.9+. See wxb/ and README.md.

import sys

from wxb.app import main

if __name__ == "__main__":
    sys.exit(main() or 0)