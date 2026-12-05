import { setStatus, deepCopy } from './dom.js';
import { postJson } from './api.js';

/* ---------- 2. model + autosave ---------- */

/* Shared mutable state — reassigned across sections, so it lives on one object. */
export const S = {
  model: null, currentKey: null, saveV: 0, dirty: false, saveTimer: null,
  liveCards: [], selectedIdx: null, dragFrom: null, dragHover: null,
  panelFields: [], PANEL_CFGS: [], uploadedNames: {}, pendingNotes: {},
  currentDevice: 'desktop',
  schema: null,   // GET /api/schema payload; null until loaded (fallbacks apply)
  rev: 0,         // server CAS token from GET /api/history; sent as __rev on save
  selectedId: null,  // the selected block's v2 id (canvas + cards agree on this)
  onConflict: null,  // set by chrome.js: (model, rev) => show the modal
};

/* Fresh block id, same shape the server mints ("b_" + 6 hex). */
export function newBlockId() { return 'b_' + Math.random().toString(16).slice(2, 8); }

var SAVE_DEBOUNCE_MS = 400;

export function currentPage() {
  if (!S.model) return null;
  var i = indexOfPage(S.currentKey);
  return i >= 0 ? S.model.pages[i] : null;
}
export function indexOfPage(key) {
  if (!S.model) return -1;
  for (var i = 0; i < S.model.pages.length; i++) if (S.model.pages[i].key === key) return i;
  return -1;
}
export function pageKeys() {
  var out = [];
  if (S.model) for (var i = 0; i < S.model.pages.length; i++) out.push(String(S.model.pages[i].key));
  return out;
}
export function firstAsset() {
  if (!S.model || !S.model.assets) return '';
  for (var k in S.model.assets) return k;
  return '';
}
export function firstAssetNames(n) {
  var out = [];
  if (!S.model || !S.model.assets) return out;
  for (var k in S.model.assets) { out.push(k); if (out.length >= n) break; }
  return out;
}
export function isButtonShape(o) {
  return o && typeof o === 'object' && typeof o.label === 'string'
    && ((typeof o.to === 'string') || (typeof o.url === 'string'));
}
export function setToFields(obj, patch) {
  if (patch.to != null) {
    obj.label = patch.label; obj.to = patch.to;
    if ('url' in obj) delete obj.url;
    if ('newtab' in obj) delete obj.newtab;
  } else {
    obj.label = patch.label; obj.url = patch.url; obj.newtab = !!patch.newtab;
    if ('to' in obj) delete obj.to;
  }
}

export function markDirty() { S.dirty = true; scheduleSave(); }
export function scheduleSave() {
  if (S.saveTimer !== null) return;
  S.saveTimer = setTimeout(performSave, SAVE_DEBOUNCE_MS);
}
export function cancelSaveTimer() {
  if (S.saveTimer !== null) { clearTimeout(S.saveTimer); S.saveTimer = null; }
}

export function syncFields() {
  for (var ci = 0; ci < S.liveCards.length; ci++) {
    var c = S.liveCards[ci];
    var i;
    for (i = 0; i < c.uiFields.length; i++) { try { c.uiFields[i](); } catch (e) {} }
    for (i = 0; i < c.rowCommits.length; i++) { try { c.rowCommits[i](); } catch (e) {} }
  }
  for (var pi = 0; pi < S.panelFields.length; pi++) { try { S.panelFields[pi](); } catch (e) {} }
  for (var pc = 0; pc < S.PANEL_CFGS.length; pc++) {
    var cfg = S.PANEL_CFGS[pc];
    if (!cfg.rowCommits) continue;
    for (var r = 0; r < cfg.rowCommits.length; r++) { try { cfg.rowCommits[r](); } catch (e) {} }
  }
}

/* One immediate save. The canvas patches the frame in place, so a successful
   save no longer reloads the iframe -- saveV still moves, which is what the
   NEXT full load (page switch, reset) uses as its cache buster. */
export async function saveNow() {
  S.saveTimer = null;
  if (!S.dirty || !S.model) return false;
  syncFields();
  setStatus('Saving', 'posting changed model to POST /api/project');
  var body = deepCopy(S.model) || {};
  body.__rev = S.rev;
  try {
    var r = await postJson('/api/project', body);
    var j = r.body;
    if (r.status === 200) {
      if (!j || j.ok !== true) throw new Error('save answered ok !== true');
      S.dirty = false;
      S.saveV += 1;
      if (j && typeof j.rev === 'number') S.rev = j.rev;
      setStatus('Autosaved', 'saved — rev ' + S.rev);
      return true;
    } else if (r.status === 409 && j && j.conflict) {
      /* Deliberately NOT advancing S.rev here: autosave must keep conflicting
         until the user resolves via the modal (Reload theirs / Overwrite with
         mine). Advancing it made the next AUTOSAVE send a matching rev and
         silently overwrite the other tab. */
      setStatus('Save conflict', 'another tab saved first (server rev ' + String(j.rev) + ') — resolve in the dialog');
      if (S.onConflict) S.onConflict(j.model, j.rev);
      else setStatus('Save conflict', 'another tab saved first (rev ' + S.rev + ') — reload the page');
      return false;
    } else if (r.status === 400) {
      var errs = (j && Array.isArray(j.errors)) ? j.errors.map(String) : ['server rejected the model'];
      setStatus('Save rejected — errors below; edit something to retry', errs.join('  ·  '));
      return false;
    } else {
      setStatus('Save error', 'HTTP ' + r.status + ' on POST /api/project');
      return false;
    }
  } catch (err) {
    setStatus('Save error', String(err) + ' — will retry on next edit');
    return false;
  }
}

export async function performSave() {
  S.saveTimer = null;
  await saveNow();
}

export function blankPage(key, title) {
  return { key: key, title: title, header_override: null, footer_override: null, blocks: [] };
}
export function normalizeModel(m) {
  if (!m || typeof m !== 'object') m = {};
  if (!m.meta || typeof m.meta !== 'object') m.meta = {};
  if (!m.meta.name) m.meta.name = 'My Site';
  if (!m.meta.language) m.meta.language = 'en';
  if (!m.theme || typeof m.theme !== 'object') m.theme = {};
  if (!m.theme.accent) m.theme.accent = '#4f8b7e';
  if (m.theme.background == null) m.theme.background = '#f9f9f7';
  if (m.theme.text == null) m.theme.text = '#1b1e20';
  if (!m.theme.font) m.theme.font = 'sans';
  if (typeof m.theme.content_width !== 'number') m.theme.content_width = 760;
  if (!m.header || typeof m.header !== 'object') m.header = {};
  if (m.header.title == null) m.header.title = String(m.meta.name);
  if (m.header.subtitle == null) m.header.subtitle = '';
  if (!('logo_asset' in m.header)) m.header.logo_asset = null;
  if (!Array.isArray(m.header.buttons)) m.header.buttons = [];
  if (!m.footer || typeof m.footer !== 'object') m.footer = {};
  if (m.footer.text == null) m.footer.text = '';
  if (!Array.isArray(m.footer.buttons)) m.footer.buttons = [];
  if (!Array.isArray(m.pages)) m.pages = [];
  if (!Array.isArray(m.designs)) m.designs = [];
  var cleanDesigns = [];
  for (var di = 0; di < m.designs.length; di++) {
    var d = m.designs[di];
    if (!d || typeof d !== 'object' || !Array.isArray(d.blocks)) continue;
    if (d.name == null) d.name = String('design ' + (di + 1));
    cleanDesigns.push({ name: String(d.name), blocks: d.blocks });
  }
  m.designs = cleanDesigns;
  var seen = {};
  for (var i = 0; i < m.pages.length; i++) {
    var p = m.pages[i];
    if (!p || typeof p !== 'object') p = blankPage('page-' + i, 'Page ' + i);
    m.pages[i] = p;
    if (!p.key || typeof p.key !== 'string') p.key = 'page-' + i;
    if (seen[p.key]) p.key = p.key + '-x' + i;
    seen[p.key] = true;
    if (p.title == null) p.title = String(p.key);
    if (!p.header_override && 'header_override' in p) p.header_override = null;
    if (!p.footer_override && 'footer_override' in p) p.footer_override = null;
    if (!Array.isArray(p.blocks)) p.blocks = [];
  }
  if (m.pages.length === 0) m.pages.push(blankPage('home', 'Home'));
  if (!m.assets || typeof m.assets !== 'object') m.assets = {};
  return m;
}