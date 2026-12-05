import { mkEl, setAttr, setStatus, EXPORT_PANEL } from './dom.js';
import { csrfToken } from './api.js';
import { S, markDirty, syncFields, blankPage } from './state.js';
import { renderCards } from './cards.js';
import { refreshPreview } from './preview.js';
import { renderSidebar } from './sidebar.js';
import { openConfirm } from './pages.js';
import { commit } from '../canvas/controller.js';
import { renderBundlePanel } from '../panels/bundle.js';

/* ---------- 11. export + reset ---------- */

export function renderExportPanel() {
  if (!EXPORT_PANEL) return;
  EXPORT_PANEL.innerHTML = '';
  var ctl = mkEl('div', 'export-ctl');
  var exBtn = mkEl('button', 'export-btn');
  exBtn.textContent = 'Export site';
  exBtn.addEventListener('click', function () { doExport(); });
  var resetBtn = mkEl('button', 'reset-btn');
  resetBtn.textContent = 'Reset to blank project…';
  resetBtn.addEventListener('click', function () {
    openConfirm(EXPORT_PANEL,
      'Reset to blank project? Uploaded assets stay, but ALL pages (and their blocks) are replaced by one empty home page.',
      function () { resetBlank(); });
  });
  ctl.appendChild(exBtn);
  ctl.appendChild(resetBtn);
  EXPORT_PANEL.appendChild(ctl);
  /* the .wxb bundle UI lives in the same group; doExport() re-renders this
     panel after a successful export, which brings the bundle section back */
  renderBundlePanel();
}

export function resetBlank() {
  syncFields();
  commit('reset', function () {
    S.model.pages = [blankPage('home', 'Home')];
    S.currentKey = 'home';
    S.selectedIdx = null;
    S.selectedId = null;
  }, { patch: 'main' });
  renderSidebar();
  renderCards();
  refreshPreview();
  setStatus('Reset', 'pages replaced by one blank home page (assets kept)');
}

export async function doExport() {
  setStatus('Exporting', 'POST /api/export');
  try {
    syncFields();
    var r = await fetch('/api/export', { method: 'POST', headers: { 'X-WXB-Token': csrfToken() } });
    if (r.status !== 200) {
      setStatus('Export failed', 'HTTP ' + r.status + ' on POST /api/export');
      return;
    }
    var ct = (r.headers.get('content-type') || '').toLowerCase();
    if (ct.indexOf('application/json') === -1) { setStatus('Export failed', 'non-JSON answer from POST /api/export'); return; }
    var j = await r.json();
    if (!j || j.ok !== true) { setStatus('Export failed', 'answer did not have ok:true'); return; }
    var count = (j.files && Array.isArray(j.files)) ? j.files.length : 0;
    var absPath = (j && j.path) ? String(j.path) : '(path not reported)';

    if (EXPORT_PANEL) {
      EXPORT_PANEL.innerHTML = '';
      renderExportPanel();
      var res = mkEl('div', 'export-result');
      var cnt = mkEl('span', 'cnt');
      cnt.textContent = 'Files written: ' + count + '  ·  at ';
      res.appendChild(cnt);
      var pathCode = mkEl('code');
      pathCode.textContent = absPath;
      res.appendChild(pathCode);
      var zipA = mkEl('a', 'zip-link');
      setAttr(zipA, 'href', '/api/export/zip');
      setAttr(zipA, 'download', 'site.zip');
      zipA.textContent = 'download site.zip';
      res.appendChild(mkEl('br')); res.appendChild(zipA);
      var viewA = mkEl('a');
      setAttr(viewA, 'href', '/export-view');
      viewA.textContent = 'browse the exported folder (/export-view)';
      res.appendChild(mkEl('br')); res.appendChild(viewA);
      var hint = mkEl('span');
      hint.textContent = 'Serve it right away: ';
      res.appendChild(mkEl('br')); res.appendChild(hint);
      var serveCode = mkEl('code');
      serveCode.textContent = 'python3 -m http.server 9000';
      res.appendChild(serveCode);
      EXPORT_PANEL.appendChild(res);
    }
    setStatus('Exported', count + ' files at ' + absPath);
  } catch (err) {
    setStatus('Export failed', String(err));
  }
}