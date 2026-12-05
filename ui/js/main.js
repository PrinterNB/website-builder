import { setStatus } from './dom.js';
import { S, normalizeModel } from './state.js';
import { renderCards } from './cards.js';
import { renderSidebar, bindSidebarControls, setFrameDevice } from './sidebar.js';
import { refreshPreview } from './preview.js';
import { renderExportPanel } from './export.js';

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
  S.model = normalizeModel(m);
  S.currentKey = String(S.model.pages[0].key);
  renderSidebar();
  renderCards();
  renderExportPanel();
  refreshPreview();
  setStatus('Loaded', 'autosave posts the changed model 400 ms after each edit (v ' + S.saveV + ')');
}
boot();