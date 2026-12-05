/* ---------- 1. helpers (DOM + shared element utilities) ---------- */

export var statusBar = document.querySelector('#status-bar');

export const SIDEBAR = document.querySelector('#sidebar');
export const SIDE_BODY = document.querySelector('#side-body');
export const FRAME = document.querySelector('#preview-frame');
export const FRAME_WRAP = document.querySelector('#frame-wrap');
export const ASSET_DATALIST = document.querySelector('#asset-options');
export const PAGE_DATALIST = document.querySelector('#page-options');
export const ADD_BODY = document.querySelector('#b-add');
export const SEC_BODY = document.querySelector('#b-sections');
export const PAGE_BODY = document.querySelector('#b-pages');
export const MENU_BODY = document.querySelector('#b-menu');
export const DESIGN_BODY = document.querySelector('#b-design');
export const DESIGN_BODY2 = document.querySelector('#b-designs');
export const CARD_AREA = document.querySelector('#b-structure');
export const EXPORT_PANEL = document.querySelector('#b-export');
export const DATA_BODY = document.querySelector('#b-data');
export const CANVAS_BAR = document.querySelector('#canvas-bar');
export const DEVICE_READ = document.querySelector('#device-read');

/* Phase 2 shell chrome: top bar, icon rail, panel host, toolbar layer. */
export const STAGE = document.querySelector('#stage');
export const STAGE_LAYER = document.querySelector('#toolbar-layer');
export const PANEL = document.querySelector('#panel');
export const PANEL_TITLE = document.querySelector('#panel-title');
export const PANEL_CLOSE = document.querySelector('#panel-close');
export const RAIL = document.querySelector('#rail');
export const TB_SITE = document.querySelector('#tb-site-name');
export const TB_UNDO = document.querySelector('#tb-undo');
export const TB_REDO = document.querySelector('#tb-redo');
export const TB_PREVIEW = document.querySelector('#tb-preview');
export const TB_EXPORT = document.querySelector('#tb-export');

export var uidSeq = 0;
export function nextId(base) { uidSeq += 1; return base + '-u' + uidSeq; }

export function mkEl(tag, cls, txt) {
  var e = document.createElement(tag);
  if (cls) e.className = cls;
  if (txt != null) e.textContent = txt;
  return e;
}
export function setAttr(node, name, v) { node.setAttribute(name, v); return node; }
export function setAttrGet(node, name) { return node.getAttribute(name); }
export function deepCopy(v) { try { return JSON.parse(JSON.stringify(v)); } catch (e) { return null; } }

export function val(node) {
  if (!node) return '';
  var t = node.tagName;
  if (t === 'DIV') {
    var s = node.innerText || '';
    s = s.replace(/ /g, ' ');
    s = s.replace(/[ \t]+\n/g, '\n');
    return s.replace(/^[\n]+|[\n]+$/g, '');
  }
  if (t === 'SELECT') {
    var i = node.selectedIndex;
    if (i == null || i < 0) i = 0;
    var o = node.options[i];
    return (o && o.value !== '') ? o.value : (o ? (o.textContent || '') : '');
  }
  return node.value == null ? '' : String(node.value);
}

export function setStatus(prefix, msg) {
  if (!statusBar) return;
  statusBar.innerHTML = '';
  if (prefix) {
    var b = mkEl('b');
    b.textContent = prefix;
    statusBar.appendChild(b);
  }
  if (msg) {
    var s = mkEl('span');
    s.textContent = ' ' + msg;
    statusBar.appendChild(s);
  }
}

export var SLUG_RE = /^[a-z][a-z0-9-]{0,31}$/;
export function slugProblem(slug) {
  if (!SLUG_RE.test(slug)) {
    if (!/^[a-z]/.test(slug)) return 'key must start with a-z';
    if (!/^[a-z0-9-]+$/.test(slug)) return 'key may only contain a-z 0-9 and hyphens';
    if (slug.length > 32) return 'key must be at most 32 chars';
    return 'invalid key: ' + slug;
  }
  return null;
}
export function isHexColor(v) { return typeof v === 'string' && /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(v); }
export function blockName(b) { return (b && typeof b === 'object' && typeof b.type === 'string') ? b.type : 'unknown'; }