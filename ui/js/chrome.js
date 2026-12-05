import { mkEl, setAttr, setStatus, PANEL, PANEL_TITLE, PANEL_CLOSE, RAIL,
         TB_SITE, TB_UNDO, TB_REDO, TB_PREVIEW, TB_EXPORT } from './dom.js';
import { S, normalizeModel } from './state.js';
import { getJson, postJson } from './api.js';
import { renderCards } from './cards.js';
import { renderSidebar } from './sidebar.js';
import { refreshPageOptions } from './pages.js';
import { doExport } from './export.js';
import { initProjects } from './projects.js';
import * as bridge from '../canvas/bridge.js';
import * as controller from '../canvas/controller.js';

/* ---------- top bar + icon rail + panel host + the conflict modal ---------- */

/* The rail switches which group sections the panel shows; chrome.css owns the
   visibility rules (#panel[data-tab="x"] .group[data-tab="x"]), so this module
   only sets attributes and never touches group display itself. */

var TAB_TITLES = {
  add: 'Add',
  pages: 'Pages & Menu',
  design: 'Site Design',
  layers: 'Page Structure',
  data: 'Collections & Items',
  settings: 'Export & Settings'
};

var currentTab = 'add';
var presenting = false;
var modalNode = null;

export function showTab(name) {
  var tab = TAB_TITLES[name] ? name : 'add';
  currentTab = tab;
  if (PANEL) setAttr(PANEL, 'data-tab', tab);
  if (RAIL) {
    var btns = RAIL.querySelectorAll ? RAIL.querySelectorAll('.rail-btn[data-panel]') : [];
    for (var i = 0; i < btns.length; i++) {
      if (btns[i].getAttribute('data-panel') === tab) setAttr(btns[i], 'data-active', '1');
      else btns[i].removeAttribute('data-active');
    }
  }
  if (PANEL_TITLE) PANEL_TITLE.textContent = TAB_TITLES[tab];
  /* a hidden panel would swallow the scrollIntoView the toolbar asks for */
  if (PANEL && PANEL.getAttribute('data-open') === '0') setPanelOpen(true, true);
}
export function currentPanelTab() { return currentTab; }

function setPanelOpen(open, quiet) {
  if (!PANEL) return;
  setAttr(PANEL, 'data-open', open ? '1' : '0');
  if (PANEL_CLOSE) setAttr(PANEL_CLOSE, 'aria-expanded', open ? 'true' : 'false');
  if (!quiet) {
    setStatus(open ? 'Panel open' : 'Presentation mode',
      open ? 'editor panel is back (360 px)'
           : 'panel collapsed — the preview fills the window (click the chevron to bring it back)');
  }
}

export function refreshTopbar() {
  if (!TB_SITE) return;
  var name = (S.model && S.model.meta && S.model.meta.name) ? String(S.model.meta.name) : 'Website Builder';
  TB_SITE.textContent = name;
  TB_SITE.title = name;
}

function syncHistoryButtons() {
  if (TB_UNDO) TB_UNDO.disabled = !controller.canUndo();
  if (TB_REDO) TB_REDO.disabled = !controller.canRedo();
}

function setPresenting(on) {
  presenting = !!on;
  bridge.post({ t: 'wb:edit-mode', on: !presenting });
  if (TB_PREVIEW) {
    if (presenting) setAttr(TB_PREVIEW, 'data-active', '1');
    else TB_PREVIEW.removeAttribute('data-active');
    TB_PREVIEW.textContent = presenting ? 'Edit' : 'Preview';
    setAttr(TB_PREVIEW, 'title', presenting
      ? 'Back to editing — show the canvas affordances'
      : 'Presentation mode — hide editor affordances');
  }
  setStatus(presenting ? 'Preview mode' : 'Edit mode',
    presenting ? 'editor affordances hidden in the canvas (the panel and top bar stay)'
               : 'canvas affordances are back');
}

export function initChrome() {
  initProjects();
  if (RAIL) {
    var btns = RAIL.querySelectorAll ? RAIL.querySelectorAll('.rail-btn[data-panel]') : [];
    for (var i = 0; i < btns.length; i++) {
      (function (btn) {
        btn.addEventListener('click', function () { showTab(btn.getAttribute('data-panel')); });
      })(btns[i]);
    }
  }
  if (PANEL_CLOSE) {
    PANEL_CLOSE.addEventListener('click', function () {
      setPanelOpen(PANEL && PANEL.getAttribute('data-open') !== '0');
    });
  }
  if (TB_UNDO) TB_UNDO.addEventListener('click', function () { controller.undo(); });
  if (TB_REDO) TB_REDO.addEventListener('click', function () { controller.redo(); });
  if (TB_PREVIEW) TB_PREVIEW.addEventListener('click', function () { setPresenting(!presenting); });
  if (TB_EXPORT) {
    TB_EXPORT.addEventListener('click', function () {
      showTab('settings');
      doExport();
    });
  }

  controller.onHistoryChange(function () { syncHistoryButtons(); refreshTopbar(); });
  syncHistoryButtons();
  refreshTopbar();

  /* keys pressed over the editor chrome itself (the canvas forwards its own;
     anything typed in a field belongs to the field) */
  document.addEventListener('keydown', function (e) {
    var t = e.target;
    var tag = t && t.tagName ? String(t.tagName).toLowerCase() : '';
    if (tag === 'input' || tag === 'textarea' || tag === 'select' ||
        (t && t.isContentEditable)) return;
    var mod = e.metaKey || e.ctrlKey;
    if (!mod) return;
    var k = e.key;
    if (k === 'z' || k === 'Z') { e.preventDefault(); if (e.shiftKey) controller.redo(); else controller.undo(); }
    else if (k === 'y') { e.preventDefault(); controller.redo(); }
    else if (k === 'd' || k === 'D') {
      if (!S.selectedId) return;
      e.preventDefault();
      controller.duplicateBlock(S.selectedId);
    }
  });
}

/* ---------- two-tab conflict ---------- */

/* A 409 means another tab saved first. The user picks: take the other tab's
   model (our unsaved edits are dropped), or force ours over theirs. */
export function showConflict(model, rev) {
  if (modalNode) return;
  var backdrop = mkEl('div', 'wb-modal-backdrop');
  var box = mkEl('div', 'wb-modal');
  setAttr(box, 'role', 'alertdialog');
  setAttr(box, 'aria-modal', 'true');
  box.appendChild(mkEl('h3')).textContent = 'This site changed in another tab';
  box.appendChild(mkEl('p')).textContent =
    'Another tab saved this project while you were editing (server revision ' + String(rev) + '). ' +
    'Reload to pick up its version and lose the changes made here, or overwrite it with the model in this tab.';

  var btns = mkEl('div', 'wb-modal-btns');
  var reload = mkEl('button', 'tb-btn');
  reload.textContent = 'Reload theirs';
  var overwrite = mkEl('button', 'tb-btn destructive');
  overwrite.textContent = 'Overwrite with mine';
  var cancel = mkEl('button', 'tb-btn');
  cancel.textContent = 'Cancel';
  btns.appendChild(reload);
  btns.appendChild(overwrite);
  btns.appendChild(cancel);
  box.appendChild(btns);
  backdrop.appendChild(box);

  function close() {
    if (modalNode && modalNode.parentNode) modalNode.parentNode.removeChild(modalNode);
    modalNode = null;
  }

  reload.addEventListener('click', function () { reloadTheirs(); close(); });
  overwrite.addEventListener('click', function () { overwriteTheirs(); close(); });
  cancel.addEventListener('click', function () { close(); });

  modalNode = backdrop;
  document.body.appendChild(backdrop);
  setStatus('Conflict', 'two tabs saved this project — pick Reload or Overwrite (rev ' + String(rev) + ')');
}

async function reloadTheirs() {
  setStatus('Reloading', 'GET /api/project + /api/history');
  var fresh = null;
  var pr = await getJson('/api/project');
  if (pr.ok && pr.body && typeof pr.body === 'object') fresh = pr.body;
  else setStatus('Reload failed', 'GET /api/project answered HTTP ' + pr.status);
  var hr = await getJson('/api/history');
  if (hr.ok && hr.body && typeof hr.body.rev === 'number') S.rev = hr.body.rev;
  if (!fresh) return;
  S.model = normalizeModel(fresh);
  if (indexOfKey(S.currentKey) < 0) S.currentKey = String(S.model.pages[0].key);
  S.selectedId = null;
  S.selectedIdx = null;
  renderSidebar();
  renderCards();
  refreshPageOptions();
  refreshTopbar();
  bridge.loadPage(S.currentKey);
  setStatus('Reloaded', 'the other tab’s version is now loaded (rev ' + S.rev + ')');
}

async function overwriteTheirs() {
  /* No __rev on purpose: the server treats an absent CAS token as a force
     save, and THIS is the explicit user choice to overwrite. Autosave keeps
     its stale rev after a 409 so it can never silently overwrite. */
  var body = JSON.parse(JSON.stringify(S.model));
  setStatus('Overwriting', 'POST /api/project (force save)');
  var r = await postJson('/api/project', body);
  if (r.status === 409 && r.body && r.body.conflict) {
    /* the other tab moved again while we were deciding */
    S.rev = r.body.rev;
    setStatus('Still conflicting', 'rev moved to ' + S.rev + ' — resolve again');
    showConflict(r.body.model, r.body.rev);
    return;
  }
  if (r.ok && r.body && typeof r.body.rev === 'number') S.rev = r.body.rev;
  S.dirty = false;
  S.saveV += 1;
  renderSidebar();
  renderCards();
  bridge.loadPage(S.currentKey);
  setStatus('Overwritten', 'this tab’s model replaced the other one (rev ' + S.rev + ')');
}

function indexOfKey(key) {
  if (!S.model || key == null) return -1;
  for (var i = 0; i < S.model.pages.length; i++) {
    if (String(S.model.pages[i].key) === String(key)) return i;
  }
  return -1;
}