/* Projects: switch the editor to another site folder without touching the
   repo's own site/. The "Open/New project…" buttons ask the SERVER to open
   the native macOS Finder picker (osascript) -- a browser page cannot open a
   Finder window itself -- then the server repoints at the chosen folder and
   this page reloads onto it. A manual absolute-path field covers non-macOS.

   Everything mutating goes through POST with the CSRF token (api.js adds it). */

import { mkEl, setStatus } from './dom.js';
import { S } from './state.js';
import { getJson, postJson } from './api.js';

var modalNode = null;
var errNode = null;
var busy = false;

function close() {
  if (modalNode && modalNode.parentNode) modalNode.parentNode.removeChild(modalNode);
  modalNode = null;
  errNode = null;
}

function showErr(msg) {
  if (errNode) errNode.textContent = String(msg || '');
  setStatus('Project', String(msg || ''));
}

/* Switch the process to `path`; on success the page reloads onto the new
   site. Unsaved edits would die in the reload, so ask first. */
async function openPath(path) {
  if (busy) return;
  if (S.dirty && !window.confirm('You have unsaved changes — switch projects anyway? They will be lost.')) return;
  busy = true;
  showErr('');
  setStatus('Switching project', 'opening ' + path);
  var r = await postJson('/api/projects/open', { path: path });
  busy = false;
  if (r.ok && r.body && r.body.ok) {
    setStatus('Switching project', 'opened — reloading');
    window.location.reload();
    return;
  }
  showErr((r.body && r.body.error) || ('HTTP ' + r.status + ' on /api/projects/open'));
}

/* Ask the server to raise the Finder dialog, then open whatever comes back.
   Cancel is not an error; a missing osascript explains the manual field. */
async function pickAndOpen(label) {
  if (busy) return;
  busy = true;
  showErr('');
  setStatus(label, 'waiting for the Finder window… (it is waiting on you)');
  var r = await postJson('/api/projects/pick', {});
  busy = false;
  if (r.ok && r.body && r.body.ok && r.body.path) { await openPath(r.body.path); return; }
  if (r.body && r.body.cancelled) { setStatus(label, 'cancelled — nothing switched'); return; }
  showErr((r.body && r.body.error) || ('HTTP ' + r.status + ' on /api/projects/pick'));
}

function recentRow(path, current) {
  var row = mkEl('button', 'tb-btn proj-row');
  row.type = 'button';
  row.textContent = path;
  row.title = current ? 'this project (currently open)' : 'open ' + path;
  if (current) row.disabled = true;
  else row.addEventListener('click', function () { openPath(path); });
  return row;
}

async function buildModal() {
  var backdrop = mkEl('div', 'wb-modal-backdrop');
  var box = mkEl('div', 'wb-modal wb-modal-wide');
  box.appendChild(mkEl('h3')).textContent = 'Projects';

  var info = await getJson('/api/projects');
  var cur = (info.ok && info.body && info.body.current) || '';
  var list = (info.ok && info.body && Array.isArray(info.body.recent)) ? info.body.recent : [];

  var p = mkEl('p');
  p.textContent = 'Current: ' + (cur || '?');
  box.appendChild(p);

  if (list.length) {
    box.appendChild(mkEl('div', 'proj-label')).textContent = 'Recent';
    var rows = mkEl('div', 'proj-rows');
    for (var i = 0; i < list.length; i++) rows.appendChild(recentRow(list[i], list[i] === cur));
    box.appendChild(rows);
  }

  errNode = mkEl('p', 'proj-err');
  box.appendChild(errNode);

  var btns = mkEl('div', 'wb-modal-btns');
  var openBtn = mkEl('button', 'tb-btn');
  openBtn.type = 'button';
  openBtn.textContent = 'Open project…';
  openBtn.title = 'Choose an existing project folder in Finder';
  openBtn.addEventListener('click', function () { pickAndOpen('Open project'); });
  var newBtn = mkEl('button', 'tb-btn');
  newBtn.type = 'button';
  newBtn.textContent = 'New project…';
  newBtn.title = 'Choose an (empty) folder in Finder — it gets seeded on first run';
  newBtn.addEventListener('click', function () { pickAndOpen('New project'); });
  var closeBtn = mkEl('button', 'tb-btn');
  closeBtn.type = 'button';
  closeBtn.textContent = 'Close';
  closeBtn.addEventListener('click', close);
  btns.appendChild(openBtn);
  btns.appendChild(newBtn);
  btns.appendChild(closeBtn);
  box.appendChild(btns);

  var manual = mkEl('div', 'proj-manual');
  var input = mkEl('input', 'proj-input');
  input.type = 'text';
  input.placeholder = '/absolute/path/to/project';
  input.spellcheck = false;
  var goBtn = mkEl('button', 'tb-btn');
  goBtn.type = 'button';
  goBtn.textContent = 'Go';
  goBtn.title = 'Open the typed absolute path (any OS)';
  async function go() {
    var v = input.value.trim();
    if (!v) { showErr('type an absolute path first'); return; }
    await openPath(v);
  }
  goBtn.addEventListener('click', go);
  input.addEventListener('keydown', function (e) { if (e.key === 'Enter') go(); });
  manual.appendChild(input);
  manual.appendChild(goBtn);
  box.appendChild(manual);

  backdrop.appendChild(box);
  backdrop.addEventListener('click', function (e) { if (e.target === backdrop) close(); });
  modalNode = backdrop;
  document.body.appendChild(backdrop);
  setStatus('Projects', 'current: ' + cur);
}

export function showProjects() {
  if (modalNode) { close(); return; }
  buildModal();
}

/* Topbar button, wired once from initChrome. */
export function initProjects() {
  var left = document.querySelector('.tb-left');
  if (!left) return;
  var btn = mkEl('button', 'tb-btn');
  btn.type = 'button';
  btn.id = 'tb-projects';
  btn.textContent = 'Projects';
  btn.title = 'Open another project folder (Finder picker) or type a path';
  btn.addEventListener('click', showProjects);
  left.insertBefore(btn, left.firstChild);
}