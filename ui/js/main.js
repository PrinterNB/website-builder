import { setStatus } from './dom.js';
import { S, normalizeModel } from './state.js';
import { getJson } from './api.js';
import { renderCards } from './cards.js';
import { renderSidebar, bindSidebarControls, setFrameDevice } from './sidebar.js';
import { renderExportPanel } from './export.js';
import { initChrome, showConflict, refreshTopbar } from './chrome.js';
import { initInspector } from '../panels/inspector.js';
import { initDataPanel } from '../panels/data.js';
import { initToolbar } from '../canvas/toolbar.js';
import * as bridge from '../canvas/bridge.js';
import * as controller from '../canvas/controller.js';

/* ---------- 12. boot ---------- */

bindSidebarControls();
setFrameDevice('desktop');

export async function boot() {
  setStatus('Loading', '/api/project …');
  var m = null;
  try {
    var r = await fetch('/api/project', { cache: 'no-store' });
    if (r.status !== 200) throw new Error('GET /api/project answered HTTP ' + r.status);
    var ct = (r.headers.get('content-type') || '').toLowerCase();
    if (ct.indexOf('application/json') === -1) throw new Error('GET /api/project answered non-JSON');
    m = await r.json();
    if (!m || typeof m !== 'object') throw new Error('project answer was not an object');
  } catch (e) {
    setStatus('Project load failed', String(e) + ' — running on a blank starter model; saves will retry while you edit.');
  }
  try {
    var sr = await fetch('/api/schema', { cache: 'no-store' });
    if (sr.status === 200) {
      var ctS = (sr.headers.get('content-type') || '').toLowerCase();
      if (ctS.indexOf('application/json') !== -1) S.schema = await sr.json();
    }
  } catch (e) { /* schema is optional: built-in fallbacks cover the type list */ }

  /* the CAS token: every save carries it as __rev, and a mismatch is a 409.
     Best-effort -- a missing history endpoint just means we save without CAS. */
  try {
    var hr = await getJson('/api/history');
    if (hr.ok && hr.body && typeof hr.body.rev === 'number') S.rev = hr.body.rev;
  } catch (e) { /* rev stays 0: the server treats a matching-or-absent rev leniently */ }

  S.model = normalizeModel(m);
  S.currentKey = String(S.model.pages[0].key);
  S.onConflict = showConflict;

  initChrome();
  initToolbar();
  controller.init();
  initInspector();
  initDataPanel();

  renderSidebar();
  renderCards();
  renderExportPanel();
  refreshTopbar();

  bridge.loadPage(S.currentKey);
  setStatus('Loaded', 'edits patch the canvas in place; autosave posts the changed model 400 ms after each edit (rev ' + S.rev + ')');
}
boot();