"""Request hardening: Origin check + CSRF token.

The editor is a localhost dev tool with no login, so the threat model is
"some other webpage (or a custom_html script in the preview) POSTing to the
editor while the user has it open". Two independent gates:

- Origin: any request that DECLARES an Origin must come from the editor's own
  origin. Requests without an Origin (curl, same-origin legacy) pass this gate
  but still need the CSRF token.
- CSRF: a per-process token, served to the editor page as a <meta> tag and
  required (X-WXB-Token header) on every mutating request. A cross-site form
  or script cannot read it; the preview iframe has an opaque origin and the
  sandbox no longer grants same-origin, so custom_html cannot fetch it either.
"""

import hmac
import secrets

from . import paths

TOKEN = secrets.token_hex(16)
META_TAG = '<meta name="wxb-csrf" content="%s">' % TOKEN


def allowed_origins():
    return {"http://localhost:%d" % paths.PORT,
            "http://127.0.0.1:%d" % paths.PORT}


def origin_ok(origin):
    """True when the request may proceed past the Origin gate."""
    if origin is None:
        return True
    return origin in allowed_origins()


def csrf_ok(headers):
    got = headers.get("X-WXB-Token") if headers is not None else None
    if not isinstance(got, str):
        return False
    return hmac.compare_digest(got, TOKEN)   # constant-time, free


def inject_csrf_meta(html_bytes):
    """Add the CSRF meta tag to the served editor page (once)."""
    text = html_bytes.decode("utf-8")
    if 'name="wxb-csrf"' in text:
        return html_bytes
    if "<head>" in text:
        text = text.replace("<head>", "<head>\n" + META_TAG, 1)
    else:
        text = META_TAG + text
    return text.encode("utf-8")