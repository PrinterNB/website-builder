import { FRAME } from '../js/dom.js';
import { S, currentPage } from '../js/state.js';

/* ---------- the parent half of the wb:* canvas protocol ---------- */

/* The frame has an opaque origin: we can never read its DOM, we only post
   messages (runtime.js is the other half). Both sides check event.source and
   the sid nonce from the wb:ready/wb:hello handshake, so a message from a
   stale frame or a custom_html script cannot reach these handlers. */

var sid = 's_' + Math.random().toString(36).slice(2, 10);
var ready = false;
var scrollCache = {};      // page key -> last known scrollY inside the frame
var rectCache = {};        // block id -> {x, y, w, h} in frame coordinates
var handlers = {};         // "wb:select" -> [fn, ...]

export function getSid() { return sid; }
export function isReady() { return ready; }
export function cachedScroll() { return scrollCache[S.currentKey] || 0; }
export function getRect(id) { return rectCache[id] || null; }
export function clearRects() { rectCache = {}; }

/* One outgoing message: stamped with the protocol version and the handshake
   nonce. '*' is the only possible target -- the frame's origin is opaque. */
export function post(msg) {
  if (!FRAME || !FRAME.contentWindow) return;
  var out = msg || {};
  out.v = 1;
  out.sid = sid;
  try { FRAME.contentWindow.postMessage(out, '*'); } catch (e) { /* frame is gone */ }
}

export function on(type, fn) {
  if (!handlers[type]) handlers[type] = [];
  handlers[type].push(fn);
}

function fire(type, msg) {
  var list = handlers[type];
  if (!list) return;
  for (var i = 0; i < list.length; i++) {
    try { list[i](msg || {}); } catch (e) { /* one bad handler must not block the rest */ }
  }
}

/* (Re)load the frame for a page. Edit mode + our nonce + the save version:
   v busts the browser cache on a full reload, and everything after load is
   patched in place through wb:patch-*. */
export function loadPage(key) {
  ready = false;
  scrollCache = {};
  rectCache = {};
  if (!FRAME) return;
  FRAME.src = '/preview/' + encodeURIComponent(String(key)) + '.html?edit=1&sid=' + sid + '&v=' + String(S.saveV);
}

window.addEventListener('message', function (e) {
  if (!FRAME || e.source !== FRAME.contentWindow) return;
  var msg = e.data;
  if (!msg || typeof msg !== 'object' || typeof msg.t !== 'string') return;
  if (msg.t.indexOf('wb:') !== 0) return;
  /* before the handshake the runtime does not know our sid yet, so an echo is
     still allowed; afterwards ONLY messages carrying our sid count -- requiring
     the nonce (not merely validating it when present) is what stops a
     custom_html script in the frame from posting sid-less wb:* messages. */
  if (ready && msg.sid !== sid) return;

  if (msg.t === 'wb:pong') return;   // liveness probe only

  if (msg.t === 'wb:ready') {
    ready = true;
    var pg = currentPage();
    var blocks = (pg && Array.isArray(pg.blocks)) ? pg.blocks : [];
    var sel = [];
    if (S.selectedId) {
      for (var i = 0; i < blocks.length; i++) {
        if (blocks[i] && blocks[i].id === S.selectedId) { sel.push(S.selectedId); break; }
      }
    }
    if (!sel.length && S.selectedIdx != null && blocks[S.selectedIdx]) sel.push(blocks[S.selectedIdx].id);
    post({ t: 'wb:hello', device: 'desktop', selection: sel,
           scrollY: scrollCache[S.currentKey] || 0, editMode: true });
    fire(msg.t, msg);
    return;
  }
  if (msg.t === 'wb:scroll') {
    scrollCache[S.currentKey] = Number(msg.y) || 0;
    fire(msg.t, msg);
    return;
  }
  if (msg.t === 'wb:measure') {
    if (msg.id && msg.rect) rectCache[msg.id] = msg.rect;
    fire(msg.t, msg);
    return;
  }
  fire(msg.t, msg);
});