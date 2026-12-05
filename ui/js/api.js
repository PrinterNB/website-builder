/* ---------- 0. API transport ---------- */

/* Every mutating route (POST) needs the CSRF token the server injected into
   the editor page as <meta name="wxb-csrf">, echoed in X-WXB-Token. The token
   is read once and cached: it is per-process and never changes while this page
   is open. Requests are same-origin and send no Origin header beyond the
   browser's own, so the server's Origin gate passes. */

var tokenCache = null;

export function csrfToken() {
  if (tokenCache !== null) return tokenCache;
  var meta = document.querySelector('meta[name="wxb-csrf"]');
  var v = meta ? (meta.getAttribute('content') || '') : '';
  tokenCache = v;
  return v;
}

/* POST a JSON body; always {ok: boolean, status: number} -- a non-JSON answer
   or a transport error comes back as {ok:false} rather than a rejection, so
   callers never need a try/catch around the request itself. */
export async function postJson(path, obj) {
  try {
    var r = await fetch(path, {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'X-WXB-Token': csrfToken() },
      body: JSON.stringify(obj)
    });
    var j = null;
    try {
      var ct = (r.headers.get('content-type') || '').toLowerCase();
      if (ct.indexOf('application/json') !== -1) j = await r.json();
    } catch (e) { /* body was not JSON: status is still meaningful */ }
    return { ok: (r.status === 200 && !!(j && j.ok === true)), status: r.status, body: j };
  } catch (err) {
    return { ok: false, status: 0, body: null, error: String(err) };
  }
}

/* GET JSON; same {ok, status, body} shape as postJson. */
export async function getJson(path) {
  try {
    var r = await fetch(path, { cache: 'no-store' });
    var j = null;
    try {
      var ct = (r.headers.get('content-type') || '').toLowerCase();
      if (ct.indexOf('application/json') !== -1) j = await r.json();
    } catch (e) { /* not JSON */ }
    return { ok: (r.status === 200 && !!(j && j.ok !== false)), status: r.status, body: j };
  } catch (err) {
    return { ok: false, status: 0, body: null, error: String(err) };
  }
}