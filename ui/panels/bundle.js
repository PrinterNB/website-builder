import { mkEl, setAttr, val, setStatus, EXPORT_PANEL } from '../js/dom.js';
import { S } from '../js/state.js';
import { csrfToken } from '../js/api.js';

/* ---------- .wxb site bundle: download + import ---------- */

/* Lives inside the settings tab's #b-export group under the Export & Reset
   controls (renderExportPanel calls renderBundlePanel, so a re-render after
   an export keeps the bundle UI). Download is a plain <a href> -- the server
   answers GET /api/bundle with a zip attachment and the browser saves it.
   Import never touches anything client-side beyond reading the File: the raw
   bytes go to POST /api/bundle/info for the confirm dialog, then to
   POST /api/bundle?mode=... for the real swap. A successful import replaces
   the WHOLE site, so the editor does a full page reload. */

var modalNode = null;

export function renderBundlePanel() {
  if (!EXPORT_PANEL) return;
  var sec = mkEl('div', 'bundle-sec');

  /* download: the browser handles the zip attachment itself */
  var dl = mkEl('a', 'bundle-link');
  setAttr(dl, 'href', '/api/bundle');
  setAttr(dl, 'download', '');
  dl.textContent = 'Download site bundle (.wxb)';
  sec.appendChild(dl);

  /* import: hidden file input + a button that clicks it */
  var row = mkEl('div', 'bundle-row');
  var imp = mkEl('button', 'bundle-btn');
  imp.textContent = 'Import .wxb…';
  imp.title = 'Replace or merge this site with a .wxb bundle';
  var fi = mkEl('input', 'bundle-file');
  setAttr(fi, 'type', 'file');
  setAttr(fi, 'accept', '.wxb,application/zip');
  fi.style.display = 'none';
  imp.addEventListener('click', function () { if (fi.click) fi.click(); });
  fi.addEventListener('change', function () {
    var f = (fi.files && fi.files.length) ? fi.files[0] : null;
    fi.value = '';   // so picking the same file again fires change
    if (f) importBundleFile(f);
  });
  row.appendChild(imp);
  row.appendChild(fi);
  sec.appendChild(row);

  var note = mkEl('div', 'bundle-note',
    'A bundle is the whole site (pages, assets, design). Importing swaps it in on the server and reloads the editor.');
  sec.appendChild(note);
  EXPORT_PANEL.appendChild(sec);
}

/* ---------- import flow ---------- */

function readArrayBuffer(file) {
  return new Promise(function (resolve, reject) {
    var r = new FileReader();
    r.onload = function () { resolve(r.result); };
    r.onerror = function () { reject(new Error('could not read the file')); };
    r.readAsArrayBuffer(file);
  });
}

/* Raw zip body + the CSRF header (the same no-multipart pattern as
   /api/upload); always resolves to {ok, status, body} -- transport errors
   come back as {ok:false, status:0} instead of a rejection. */
async function postRaw(path, buf) {
  try {
    var r = await fetch(path, {
      method: 'POST',
      headers: { 'X-WXB-Token': csrfToken() },
      body: buf
    });
    var j = null;
    try { j = await r.json(); } catch (e) { /* non-JSON answer */ }
    return { ok: (r.status === 200 && !!(j && j.ok === true)), status: r.status, body: j };
  } catch (err) {
    return { ok: false, status: 0, body: null, error: String(err) };
  }
}

async function importBundleFile(file) {
  setStatus('Bundle import', 'reading ' + String(file.name) + '…');
  var buf;
  try {
    buf = await readArrayBuffer(file);
  } catch (err) {
    setStatus('Bundle import failed', String(err));
    return;
  }
  setStatus('Bundle import', 'POST /api/bundle/info (' + file.size + ' bytes)');
  var info = await postRaw('/api/bundle/info', buf);
  if (!info.ok) {
    var why = (info.body && info.body.error) ? String(info.body.error)
            : (info.status === 0 ? String(info.error || 'no answer from the server')
                                 : 'HTTP ' + info.status + ' on POST /api/bundle/info');
    setStatus('Bundle import refused', why);
    return;
  }
  showBundleModal(info.body || {}, buf, file);
}

/* The confirm dialog: what is in the bundle, the warnings the server raised,
   and the replace/merge choice. The body shape is read leniently -- the live
   server answers flat ({name, model_version, created, files, pages, assets,
   warnings}); the plan document described manifest:{...}. */
function showBundleModal(info, buf, file) {
  if (modalNode) return;   // one dialog at a time
  var man = (info.manifest && typeof info.manifest === 'object') ? info.manifest : info;

  var backdrop = mkEl('div', 'wb-modal-backdrop');
  var box = mkEl('div', 'wb-modal');
  setAttr(box, 'role', 'alertdialog');
  setAttr(box, 'aria-modal', 'true');
  box.appendChild(mkEl('h3')).textContent = 'Import "' + String(file.name) + '"?';

  function infoRow(labelTxt, valueTxt) {
    var d = mkEl('div', 'bundle-info-row');
    d.appendChild(mkEl('span', 'bundle-info-k', labelTxt));
    d.appendChild(mkEl('span', 'bundle-info-v', valueTxt));
    box.appendChild(d);
  }
  infoRow('name', man.name != null ? String(man.name) : '(unknown)');
  infoRow('created', man.created != null ? String(man.created) : '(unknown)');
  infoRow('model version', man.model_version != null ? String(man.model_version) : '(unknown)');
  if (man.current_model_version != null) infoRow('this builder reads', 'model v' + String(man.current_model_version));
  infoRow('files', man.files != null ? String(man.files) : '?');
  infoRow('pages', man.pages != null ? String(man.pages) : '?');
  infoRow('assets', man.assets != null ? String(man.assets) : '?');

  var warnings = Array.isArray(info.warnings) ? info.warnings : [];
  if (warnings.length) {
    var w = mkEl('div', 'bundle-warn');
    for (var wi = 0; wi < warnings.length; wi++) {
      w.appendChild(mkEl('div', 'bundle-warn-line', '• ' + String(warnings[wi])));
    }
    box.appendChild(w);
  }

  box.appendChild(mkEl('p')).textContent =
    'Replace swaps the whole site for this bundle (the server keeps one previous generation). '
    + 'Merge keeps the site’s existing asset files and appends the bundle’s. The editor reloads after either.';

  var modeSel = mkEl('select', 'bundle-mode');
  var oRep = mkEl('option'); setAttr(oRep, 'value', 'replace'); oRep.textContent = 'Replace the whole site';
  var oMrg = mkEl('option'); setAttr(oMrg, 'value', 'merge'); oMrg.textContent = 'Merge (keep existing assets)';
  modeSel.appendChild(oRep);
  modeSel.appendChild(oMrg);
  var modeRow = mkEl('div', 'bundle-mode-row');
  modeRow.appendChild(mkEl('span', 'bundle-info-k', 'mode'));
  modeRow.appendChild(modeSel);
  box.appendChild(modeRow);

  var btns = mkEl('div', 'wb-modal-btns');
  var go = mkEl('button', 'tb-btn tb-primary');
  go.textContent = 'Import';
  var cancel = mkEl('button', 'tb-btn');
  cancel.textContent = 'Cancel';
  btns.appendChild(go);
  btns.appendChild(cancel);
  box.appendChild(btns);
  backdrop.appendChild(box);

  function close() {
    if (modalNode && modalNode.parentNode) modalNode.parentNode.removeChild(modalNode);
    modalNode = null;
  }
  cancel.addEventListener('click', function () { close(); });
  go.addEventListener('click', function () {
    var mode = (val(modeSel) === 'merge') ? 'merge' : 'replace';
    go.disabled = true;
    cancel.disabled = true;
    close();
    runBundleImport(buf, mode);
  });

  modalNode = backdrop;
  document.body.appendChild(backdrop);
  setStatus('Bundle ready', String(info.pages != null ? info.pages : '?') + ' pages, '
    + String(info.assets != null ? info.assets : '?') + ' assets — pick Replace or Merge');
}

/* The real import. On ok the whole site changed underneath us, so the only
   honest move is a full editor reload; on any refusal the error goes to the
   status line and the editor keeps running untouched. */
async function runBundleImport(buf, mode) {
  if (!S.model) { setStatus('Bundle import refused', 'no project is loaded'); return; }
  setStatus('Importing', 'POST /api/bundle?mode=' + mode);
  var r = await postRaw('/api/bundle?mode=' + encodeURIComponent(mode), buf);
  if (!r.ok) {
    var why = (r.body && r.body.error) ? String(r.body.error)
            : (r.status === 0 ? String(r.error || 'no answer from the server')
                              : 'HTTP ' + r.status + ' on POST /api/bundle');
    setStatus('Bundle import refused', why);
    return;
  }
  if (r.body && typeof r.body.rev === 'number') S.rev = r.body.rev;
  S.dirty = false;   // the server now holds the imported model; reload picks it up
  setStatus('Imported', 'site imported (' + String(r.body.pages != null ? r.body.pages : '?')
    + ' pages) — reloading the editor…');
  if (typeof location !== 'undefined' && location.reload) location.reload();
}