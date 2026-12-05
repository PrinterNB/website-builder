import { setStatus, deepCopy } from '../js/dom.js';
import { S, currentPage, newBlockId, scheduleSave, syncFields } from '../js/state.js';
import { renderCards } from '../js/cards.js';
import { renderSidebar } from '../js/sidebar.js';
import { postJson } from '../js/api.js';
import { makeDefaultBlock, insertBlocks, PRESETS, fillPresetAssets } from '../js/add.js';
import { switchPage } from '../js/pages.js';
import * as bridge from './bridge.js';

/* ---------- the single writer of the model for canvas operations ---------- */

/* Every structural change goes through commit(): it snapshots the model first,
   so undo/redo can restore whole states, and it schedules the canvas patch
   (wb:patch-nodes for prop edits, wb:patch-main for structural ones). The
   canvas and the sidebar cards are two views of one model; nothing else writes. */

var undoStack = [];
var redoStack = [];
var historyHooks = [];
var selectionHooks = [];
var MAX_HISTORY = 100;
var COALESCE_MS = 800;

var patchTimer = null;
var pendingBlocks = {};        // id -> true, waiting for the next block patch
var mainTimer = null;
var themeTimer = null;

/* ---------- undo / redo ---------- */

export function canUndo() { return undoStack.length > 0; }
export function canRedo() { return redoStack.length > 0; }
export function onHistoryChange(fn) { if (typeof fn === 'function') historyHooks.push(fn); }
export function onSelectionChange(fn) { if (typeof fn === 'function') selectionHooks.push(fn); }

function fireHistory(label) {
  for (var i = 0; i < historyHooks.length; i++) {
    try { historyHooks[i](label); } catch (e) { /* keep the other listeners running */ }
  }
}
function fireSelection() {
  for (var i = 0; i < selectionHooks.length; i++) {
    try { selectionHooks[i](S.selectedId); } catch (e) { /* ditto */ }
  }
}

/* label + mutate: snapshot BEFORE, run the mutation, push, autosave. Rapid
   repeats of the same label (typing a heading letter by letter) coalesce into
   one history entry, keeping the ORIGINAL before-snapshot. */
export function commit(label, mutate, opts) {
  if (!S.model || typeof mutate !== 'function') return false;
  var before = deepCopy(S.model);
  var o = opts || {};
  syncFields();
  try {
    mutate();
  } catch (e) {
    setStatus('Edit failed', String(e));
    return false;
  }
  var now = Date.now();
  var top = undoStack.length ? undoStack[undoStack.length - 1] : null;
  if (top && top.label === label && (now - top.at) < COALESCE_MS) {
    top.at = now;
  } else {
    undoStack.push({ label: label, before: before, at: now });
    while (undoStack.length > MAX_HISTORY) undoStack.shift();
  }
  redoStack.length = 0;
  S.dirty = true;
  scheduleSave();
  if (o.patch === 'main') scheduleMainPatch();
  fireHistory(label);
  return true;
}

/* Undo/redo are themselves undoable: the state being left goes onto the other
   stack, so a wrong undo can itself be undone. */
export function undo() {
  if (!undoStack.length) { setStatus('Nothing to undo', 'the history stack is empty'); return false; }
  var entry = undoStack.pop();
  redoStack.push({ label: entry.label, before: deepCopy(S.model), at: Date.now() });
  applySnapshot(entry.before, 'Undid ' + entry.label);
  return true;
}

export function redo() {
  if (!redoStack.length) { setStatus('Nothing to redo', 'the redo stack is empty'); return false; }
  var entry = redoStack.pop();
  undoStack.push({ label: entry.label, before: deepCopy(S.model), at: Date.now() });
  applySnapshot(entry.before, 'Redid ' + entry.label);
  return true;
}

function applySnapshot(snapshot, statusMsg) {
  S.model = snapshot;
  var pg = currentPage();
  var blocks = (pg && Array.isArray(pg.blocks)) ? pg.blocks : [];
  /* selectedIdx points at a position that no longer means the same block */
  var keep = null;
  if (S.selectedId) {
    for (var i = 0; i < blocks.length; i++) {
      if (blocks[i] && blocks[i].id === S.selectedId) { keep = i; break; }
    }
  }
  S.selectedIdx = keep;
  if (S.selectedId == null && keep != null) S.selectedId = blocks[keep].id;
  if (S.selectedId != null && keep == null) S.selectedId = null;
  S.dirty = true;
  scheduleSave();
  renderSidebar();
  renderCards();
  scheduleMainPatch();
  fireHistory(statusMsg);
  fireSelection();
  setStatus(statusMsg, 'model restored — autosave posts the change');
}

/* ---------- block ops by id ---------- */

function findBlock(id) {
  var pg = currentPage();
  if (!pg || !Array.isArray(pg.blocks) || id == null) return { page: pg, block: null, idx: -1 };
  for (var i = 0; i < pg.blocks.length; i++) {
    if (pg.blocks[i] && pg.blocks[i].id === id) return { page: pg, block: pg.blocks[i], idx: i };
  }
  return { page: pg, block: null, idx: -1 };
}
function blocksOf(pg) {
  if (!pg) return [];
  if (!Array.isArray(pg.blocks)) pg.blocks = [];
  return pg.blocks;
}
function selectIdx(i) {
  S.selectedIdx = (i == null || i < 0) ? null : i;
}

export function insertBlockAt(type, index) {
  var pg = currentPage();
  if (!pg) return false;
  var node = makeDefaultBlock(type);
  if (!node) return false;
  var made = commit('insert:' + type, function () {
    var arr = blocksOf(pg);
    var pos = clampIndex(index, arr.length);
    arr.splice(pos, 0, node);
    selectIdx(pos);
  }, { patch: 'main' });
  if (!made) return false;
  S.selectedId = node.id;
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [node.id] });
  fireSelection();
  setStatus('Added', type + ' block inserted on page "' + S.currentKey + '"');
  return true;
}

/* PRESETS[i] inserted whole: every block gets a fresh id, the last one is
   selected so the floating toolbar lands on it. */
export function insertPresetAt(i, index) {
  var pg = currentPage();
  if (!pg) return false;
  if (isNaN(i) || i < 0 || i >= PRESETS.length) return false;
  var made = deepCopy(PRESETS[i].blocks);
  if (!made || !made.length) return false;
  fillPresetAssets(made);
  var ids = [];
  var ok = commit('insert-preset', function () {
    var arr = blocksOf(pg);
    var pos = clampIndex(index, arr.length);
    for (var k = 0; k < made.length; k++) {
      var node = made[k];
      if (node && typeof node === 'object') {
        node.id = newBlockId();
        if (!node.props || typeof node.props !== 'object') node.props = {};
        ids.push(node.id);
      }
      arr.splice(pos + k, 0, node);
    }
    selectIdx(pos + made.length - 1);
  }, { patch: 'main' });
  if (!ok) return false;
  var last = ids.length ? ids[ids.length - 1] : null;
  S.selectedId = last;
  renderCards();
  renderSidebar();
  if (last) bridge.post({ t: 'wb:select', ids: [last] });
  fireSelection();
  setStatus('Section added', PRESETS[i].name + ' — ' + made.length + ' block(s) on page "' + S.currentKey + '"');
  return true;
}

export function deleteBlock(id) {
  var found = findBlock(id);
  if (!found.block) { setStatus('Delete refused', 'that block is no longer on this page'); return false; }
  var at = found.idx;
  var pg = found.page;
  var ok = commit('delete', function () {
    var arr = blocksOf(pg);
    arr.splice(at, 1);
    if (S.selectedIdx === at) selectIdx(null);
    else if (S.selectedIdx > at) selectIdx(S.selectedIdx - 1);
  }, { patch: 'main' });
  if (!ok) return false;
  S.selectedId = null;
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [] });
  fireSelection();
  setStatus('Deleted', 'block #' + (at + 1) + ' removed from page "' + S.currentKey + '"');
  return true;
}

export function duplicateBlock(id) {
  var found = findBlock(id);
  if (!found.block) { setStatus('Duplicate refused', 'that block is no longer on this page'); return false; }
  var at = found.idx;
  var pg = found.page;
  var dupId = newBlockId();
  var ok = commit('duplicate', function () {
    var arr = blocksOf(pg);
    var dup = deepCopy(arr[at]);
    if (dup && typeof dup === 'object') dup.id = dupId;
    arr.splice(at + 1, 0, dup);
    selectIdx(at + 1);
  }, { patch: 'main' });
  if (!ok) return false;
  S.selectedId = dupId;
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [dupId] });
  fireSelection();
  setStatus('Duplicated', 'block #' + (at + 1) + ' copied below on page "' + S.currentKey + '"');
  return true;
}

function clampIndex(i, len) {
  var n = Number(i);
  if (!isFinite(n)) return len;
  return Math.max(0, Math.min(len, Math.round(n)));
}

/* index is a FINAL position: where the block should sit in the page once the
   move is done (0 = first). That is the same coordinate the runtime reports for
   a drop, so no adjust-when-moving-down arithmetic is needed here -- the caller
   (insertFromDrop) only translates a same-page reorder. */
export function moveBlockTo(id, index) {
  var found = findBlock(id);
  if (!found.block) return false;
  var at = found.idx;
  var pg = found.page;
  var to = clampIndex(index, found.page.blocks.length);
  if (to === at) return false;
  var target = to;
  var ok = commit('move', function () {
    var arr = blocksOf(pg);
    var moved = arr.splice(at, 1)[0];
    arr.splice(target, 0, moved);
    selectIdx(target);
  }, { patch: 'main' });
  if (!ok) return false;
  S.selectedId = id;
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [id] });
  fireSelection();
  setStatus('Moved', 'block moved to position ' + (target + 1) + ' of ' + pg.blocks.length);
  return true;
}

export function moveBlockBy(id, dir) {
  var found = findBlock(id);
  if (!found.block) return false;
  var to = found.idx + (dir < 0 ? -1 : 1);
  if (to < 0 || to >= found.page.blocks.length) {
    setStatus('Move refused', 'that block is already at the ' + (dir < 0 ? 'top' : 'bottom') + ' of the page');
    return false;
  }
  return moveBlockTo(id, to);
}

/* The one prop write the canvas drives. NOT undoable on its own (inline
   commits arrive per keystroke and coalesce into one entry by label), but the
   canvas gets a patched block back within 120 ms. syncFields() is deliberately
   NOT called: the sidebar may hold stale values that would clobber the canvas
   edit. */
export function updateProp(id, key, value) {
  if (!S.model || id == null || key == null) return false;
  var found = findBlock(id);
  if (!found.block) return false;
  var props = (found.block.props && typeof found.block.props === 'object')
    ? found.block.props : (found.block.props = {});
  if (props[key] === value) return false;
  props[key] = value;
  S.dirty = true;
  scheduleSave();
  scheduleBlockPatch(id);
  renderCards();
  return true;
}

/* a drop from the runtime: a chip type, a preset index, or an existing block
   being reordered. The runtime's index counts top-level wrappers of
   main.content, which after a same-page reorder is exactly the final position. */
export function insertFromDrop(msg) {
  var m = msg || {};
  var index = m.index;
  if (m.moveId) {
    if (findBlock(m.moveId).block == null) { setStatus('Drop refused', 'that block is no longer on this page'); return; }
    if (!moveBlockTo(m.moveId, index)) setStatus('Drop ignored', 'that block is already there');
    return;
  }
  if (m.presetId != null && m.presetId !== '') {
    if (!insertPresetAt(Number(m.presetId), index)) setStatus('Drop refused', 'no such section');
    return;
  }
  if (m.type) {
    if (!insertBlockAt(m.type, index)) setStatus('Drop refused', 'no page selected');
    return;
  }
  setStatus('Drop ignored', 'the drop carried no block, section or move id');
}

/* ---------- keys forwarded from the frame ---------- */

export function handleKey(msg) {
  var m = msg || {};
  var mod = !!m.meta || !!m.ctrl;
  var k = String(m.key || '');
  if (mod && (k === 'z' || k === 'Z')) { if (m.shift) redo(); else undo(); return; }
  if (m.ctrl && k === 'y') { redo(); return; }
  if (mod && (k === 'd' || k === 'D')) {
    if (!S.selectedId) { setStatus('Duplicate refused', 'select a block on the canvas first'); return; }
    duplicateBlock(S.selectedId);
    return;
  }
  if (k === 'Delete' || k === 'Backspace') {
    if (!S.selectedId) { setStatus('Delete refused', 'select a block on the canvas first'); return; }
    deleteBlock(S.selectedId);
  }
}

/* ---------- patch scheduling ---------- */

var PATCH_MS = 120;
var THEME_MS = 250;

/* Debounced: many prop edits inside one typing burst collapse into one
   /api/render-blocks round trip carrying every touched block. */
export function scheduleBlockPatch(id) {
  if (id == null) return;
  pendingBlocks[String(id)] = true;
  if (patchTimer !== null) return;
  patchTimer = setTimeout(runBlockPatch, PATCH_MS);
}

async function runBlockPatch() {
  patchTimer = null;
  var ids = [];
  for (var k in pendingBlocks) { ids.push(k); delete pendingBlocks[k]; }
  if (!ids.length) return;
  var pg = currentPage();
  var blocks = (pg && Array.isArray(pg.blocks)) ? pg.blocks : [];
  var want = [];
  for (var i = 0; i < blocks.length; i++) {
    var b = blocks[i];
    if (!b || typeof b !== 'object' || b.id == null) continue;
    if (ids.indexOf(String(b.id)) >= 0 && want.indexOf(b) < 0) want.push(b);
  }
  if (!want.length) return;
  var r = await postJson('/api/render-blocks', { blocks: want });
  if (!r.ok || !r.body || !Array.isArray(r.body.html)) {
    if (r.status !== 0) setStatus('Canvas patch failed', 'HTTP ' + r.status + ' on POST /api/render-blocks');
    return;
  }
  var nodes = [];
  for (var hi = 0; hi < want.length; hi++) {
    if (typeof r.body.html[hi] === 'string') nodes.push({ id: want[hi].id, html: r.body.html[hi] });
  }
  if (nodes.length) bridge.post({ t: 'wb:patch-nodes', nodes: nodes });
}

/* Structure changed (insert/delete/move/undo/redo, or anything that rewrote
   the page): ask the server for the whole main + header + footer and swap it
   in. The frame keeps its own scroll and re-measures the selection after. */
export function scheduleMainPatch() {
  if (mainTimer !== null) return;
  mainTimer = setTimeout(runMainPatch, PATCH_MS);
}

export function patchMainNow() {
  if (mainTimer !== null) { clearTimeout(mainTimer); mainTimer = null; }
  runMainPatch();
}

async function runMainPatch() {
  mainTimer = null;
  if (!S.currentKey) return;
  var r = await postJson('/api/render-page', { key: String(S.currentKey) });
  if (!r.ok || !r.body) {
    if (r.status !== 0) setStatus('Canvas refresh failed', 'HTTP ' + r.status + ' on POST /api/render-page');
    return;
  }
  if (r.body.key && r.body.key !== S.currentKey) return;  // the page moved on while we asked
  bridge.post({
    t: 'wb:patch-main',
    html: r.body.html || '',
    css: r.body.css || '',
    header: r.body.header == null ? '' : r.body.header,
    footer: r.body.footer == null ? '' : r.body.footer
  });
}

/* Theme knobs live in style.css, which the frame re-fetches with a cache-buster
   -- a slower debounce because dragging a slider fires constantly. */
export function scheduleThemePatch() {
  if (themeTimer !== null) return;
  themeTimer = setTimeout(runThemePatch, THEME_MS);
}

function runThemePatch() {
  themeTimer = null;
  bridge.post({ t: 'wb:patch-theme' });
}

/* ---------- selection (canvas -> sidebar) ---------- */

export function setSelection(ids) {
  var id = (ids && ids.length) ? String(ids[0]) : null;
  if (id != null && id !== '' && findBlock(id).block == null) id = null;
  S.selectedId = id;
  var pg = currentPage();
  var blocks = (pg && Array.isArray(pg.blocks)) ? pg.blocks : [];
  var at = -1;
  if (id != null) {
    for (var i = 0; i < blocks.length; i++) {
      if (blocks[i] && blocks[i].id === id) { at = i; break; }
    }
  }
  S.selectedIdx = (at >= 0) ? at : null;
  paintCards();
  fireSelection();
}

/* Move the .selected class without rebuilding the cards: a full renderCards()
   here would blow away focus and scroll inside the panel on every canvas click. */
export function paintCards() {
  for (var li = 0; li < S.liveCards.length; li++) {
    var c = S.liveCards[li];
    if (!c || !c.root || !c.root.classList) continue;
    if (S.selectedIdx != null && c.idx === S.selectedIdx) c.root.classList.add('selected');
    else c.root.classList.remove('selected');
  }
}

/* ---------- runtime message wiring (called once from main.js) ---------- */

export function init() {
  bridge.on('wb:select', function (msg) { setSelection(msg.ids || []); });
  bridge.on('wb:commit', function (msg) { updateProp(msg.id, msg.field, msg.value); });
  bridge.on('wb:key', function (msg) { handleKey(msg); });
  bridge.on('wb:drop', function (msg) { insertFromDrop(msg); });
  bridge.on('wb:link', function (msg) { followLink(msg.href); });
  bridge.on('wb:need-main', function () { patchMainNow(); });
}

/* The runtime reports an internal click on a page link; we switch pages here
   so currentKey stays in sync instead of the frame navigating away. */
function followLink(href) {
  var h = String(href == null ? '' : href);
  var key = null;
  var m = h.match(/^\/preview\/([a-z0-9-]+)\.html/);
  if (m) key = m[1];
  else {
    var base = h.split('#')[0].split('?')[0];
    if (base === 'index.html') key = 'home';
    else if (/^[a-z0-9-]+\.html$/.test(base)) key = base.slice(0, -5);
  }
  if (!key) { setStatus('Link ignored', 'no page key in "' + h + '"'); return; }
  if (key === 'index') key = 'home';
  var pg = currentPage();
  var exists = false;
  if (pg && S.model) {
    for (var i = 0; i < S.model.pages.length; i++) {
      if (String(S.model.pages[i].key) === key) { exists = true; break; }
    }
  }
  if (!exists) { setStatus('Link ignored', 'page "' + key + '" is not in the project'); return; }
  switchPage(key);
}

/* presentation mode: hide the frame's own affordances */
export function setEditMode(on) {
  bridge.post({ t: 'wb:edit-mode', on: !!on });
}