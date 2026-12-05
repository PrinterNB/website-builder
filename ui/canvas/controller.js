import { setStatus, deepCopy } from '../js/dom.js';
import { S, currentPage, newBlockId, scheduleSave, syncFields } from '../js/state.js';
import { renderCards } from '../js/cards.js';
import { renderSidebar } from '../js/sidebar.js';
import { postJson } from '../js/api.js';
import { makeDefaultBlock, PRESETS, fillPresetAssets } from '../js/add.js';
import { schemaPresets, childTypesFor, isContainerType, maxChildrenFor } from '../js/schema.js';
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
/* The undo-stack half of commit(), for the hot prop-write path: those mutate
   in place (no mutate callback, no syncFields) but MUST still land on the
   undo stack, or every inspector/canvas text edit is unundoable. Same label
   coalescing as commit(): 800ms window, cap 100. */
function pushUndo(label) {
  var before = deepCopy(S.model);
  var now = Date.now();
  var top = undoStack.length ? undoStack[undoStack.length - 1] : null;
  if (top && top.label === label && (now - top.at) < COALESCE_MS) {
    top.at = now;
  } else {
    undoStack.push({ label: label, before: before, at: now });
    while (undoStack.length > MAX_HISTORY) undoStack.shift();
  }
  redoStack.length = 0;
  fireHistory(label);
}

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
  /* selectedIdx points at a position that no longer means the same block;
     a nested selection keeps its id (selectedIdx stays null) as long as the
     recursive scan still finds it somewhere in the tree */
  var keep = null;
  if (S.selectedId) {
    for (var i = 0; i < blocks.length; i++) {
      if (blocks[i] && blocks[i].id === S.selectedId) { keep = i; break; }
    }
    if (keep == null && findBlock(S.selectedId).block == null) S.selectedId = null;
  }
  S.selectedIdx = keep;
  if (S.selectedId == null && keep != null) S.selectedId = blocks[keep].id;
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

/* Find a block ANYWHERE in the current page's tree (containers nest under
   `children`). Returns the containing sibling array too, so delete/duplicate/
   move work at any depth. Exported: the layers panel and the inspector use
   it to resolve the selection. */
export function findBlock(id) {
  var pg = currentPage();
  var empty = { page: pg, block: null, idx: -1, arr: null, parent: null };
  if (!pg || !Array.isArray(pg.blocks) || id == null) return empty;
  for (var i = 0; i < pg.blocks.length; i++) {
    var hit = scanTree(pg.blocks[i], pg.blocks, null, id);
    if (hit) return hit;
  }
  return empty;
}
function scanTree(node, arr, parent, id) {
  if (!node || typeof node !== 'object') return null;
  if (node.id === id) return { page: currentPage(), block: node, idx: arr.indexOf(node), arr: arr, parent: parent };
  if (Array.isArray(node.children)) {
    for (var i = 0; i < node.children.length; i++) {
      var hit = scanTree(node.children[i], node.children, node, id);
      if (hit) return hit;
    }
  }
  return null;
}
function blocksOf(pg) {
  if (!pg) return [];
  if (!Array.isArray(pg.blocks)) pg.blocks = [];
  return pg.blocks;
}
function selectIdx(i) {
  S.selectedIdx = (i == null || i < 0) ? null : i;
}

/* The server's placement rules (registry/validate.py _PARENT_RULES) keep some
   types off the page root; the schema does not carry them, so the one
   columns-only type is listed here. insertBlockAt/appendBlock refuse it. */
var ROOT_BANNED = ['column'];

export function insertBlockAt(type, index) {
  var pg = currentPage();
  if (!pg) return false;
  if (ROOT_BANNED.indexOf(type) >= 0) {
    setStatus('Insert refused', 'a ' + type + ' block can only sit inside a columns block — add it from the columns inspector');
    return false;
  }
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

/* Preset i inserted whole (the schema's presets when loaded, else the client
   PRESETS — same order, so a runtime presetId stays valid either way): every
   block gets a fresh id, the last one is selected so the floating toolbar
   lands on it. */
export function insertPresetAt(i, index) {
  var pg = currentPage();
  if (!pg) return false;
  var list = schemaPresets() || PRESETS;
  if (isNaN(i) || i < 0 || i >= list.length) return false;
  var made = deepCopy(list[i].blocks);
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
  setStatus('Section added', String(list[i].name || 'preset') + ' — ' + made.length + ' block(s) on page "' + S.currentKey + '"');
  return true;
}

/* Deletes the block wherever it sits — a container takes its whole subtree
   with it. Selection clears: the block is gone. */
export function deleteBlock(id) {
  var found = findBlock(id);
  if (!found.block) { setStatus('Delete refused', 'that block is no longer on this page'); return false; }
  var typeName = String(found.block.type || 'block');
  var ok = commit('delete', function () {
    var f2 = findBlock(id);
    if (!f2.block || !f2.arr) return;
    f2.arr.splice(f2.idx, 1);
  }, { patch: 'main' });
  if (!ok) return false;
  S.selectedId = null;
  selectIdx(null);
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [] });
  fireSelection();
  setStatus('Deleted', typeName + ' removed from page "' + S.currentKey + '"');
  return true;
}

/* The copy lands right below the original — in the same sibling list, so a
   duplicated container keeps its subtree. */
export function duplicateBlock(id) {
  var found = findBlock(id);
  if (!found.block) { setStatus('Duplicate refused', 'that block is no longer on this page'); return false; }
  var dupId = newBlockId();
  var pg = found.page;
  var isTop = (found.arr === blocksOf(pg));
  var newTopIdx = found.idx + 1;
  var ok = commit('duplicate', function () {
    var f2 = findBlock(id);
    if (!f2.block || !f2.arr) return;
    var dup = deepCopy(f2.block);
    if (dup && typeof dup === 'object') dup.id = dupId;
    f2.arr.splice(f2.idx + 1, 0, dup);
  }, { patch: 'main' });
  if (!ok) return false;
  S.selectedId = dupId;
  selectIdx(isTop ? newTopIdx : null);
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [dupId] });
  fireSelection();
  setStatus('Duplicated', 'block copied below on page "' + S.currentKey + '"');
  return true;
}

function clampIndex(i, len) {
  var n = Number(i);
  if (!isFinite(n)) return len;
  return Math.max(0, Math.min(len, Math.round(n)));
}

/* index is a FINAL position: where the block should sit in its sibling list
   once the move is done (0 = first). That is the same coordinate the runtime
   reports for a drop, so no adjust-when-moving-down arithmetic is needed here
   -- the caller (insertFromDrop) only translates a same-page reorder. For a
   nested block the list is the container's `children`. */
export function moveBlockTo(id, index) {
  var found = findBlock(id);
  if (!found.block || !found.arr) return false;
  var at = found.idx;
  var arr = found.arr;
  var to = clampIndex(index, arr.length);
  if (to === at) return false;
  var ok = commit('move', function () {
    var f2 = findBlock(id);
    if (!f2.block || !f2.arr) return;
    var moved = f2.arr.splice(f2.idx, 1)[0];
    f2.arr.splice(to, 0, moved);
  }, { patch: 'main' });
  if (!ok) return false;
  S.selectedId = id;
  if (arr === blocksOf(found.page)) selectIdx(to);
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [id] });
  fireSelection();
  setStatus('Moved', 'block moved to position ' + (to + 1) + ' of ' + arr.length);
  return true;
}

export function moveBlockBy(id, dir) {
  var found = findBlock(id);
  if (!found.block || !found.arr) return false;
  var to = found.idx + (dir < 0 ? -1 : 1);
  if (to < 0 || to >= found.arr.length) {
    setStatus('Move refused', 'that block is already at the ' + (dir < 0 ? 'top' : 'bottom') + ' of its list');
    return false;
  }
  return moveBlockTo(id, to);
}

/* Layers-panel up/down: swap the block with its neighbour in the sibling list
   (parentIdOrNull is documentation only — findBlock locates the list itself).
   Undoable like every structural op, and the canvas gets a patched page. */
export function moveChild(parentIdOrNull, id, dir) {
  return moveBlockBy(id, dir < 0 ? -1 : 1);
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
  pushUndo('prop:' + id + ':' + key);
  props[key] = value;
  S.dirty = true;
  scheduleSave();
  scheduleBlockPatch(id);
  renderCards();
  return true;
}

/* Delete a prop outright (the link control's "no link" mode, an emptied
   optional slug/anchor): same shape as updateProp, minus the value. */
export function removeProp(id, key) {
  if (!S.model || id == null || key == null) return false;
  var found = findBlock(id);
  if (!found.block) return false;
  var props = found.block.props;
  if (!props || typeof props !== 'object' || !(key in props)) return false;
  pushUndo('prop:' + id + ':' + key);
  delete props[key];
  S.dirty = true;
  scheduleSave();
  scheduleBlockPatch(id);
  renderCards();
  return true;
}

/* A responsive (style) override for one breakpoint: node.style.mobile[key].
   An empty value removes the override. The generated classes live in the page
   stylesheet, so this schedules the main patch, not a block patch. */
export function updateStyleMobile(id, key, value) {
  if (!S.model || id == null || key == null) return false;
  var found = findBlock(id);
  if (!found.block) return false;
  var node = found.block;
  var empty = (value == null || value === '');
  var style = (node.style && typeof node.style === 'object') ? node.style : null;
  var mob = (style && style.mobile && typeof style.mobile === 'object') ? style.mobile : null;
  if (empty) {
    if (!mob || !(key in mob)) return false;
    pushUndo('style:' + id + ':' + key);
    delete mob[key];
    if (!mob || Object.keys(mob).length === 0) {
      if (style) {
        delete style.mobile;
        if (Object.keys(style).length === 0) delete node.style;
      }
    }
  } else {
    if (!style) style = (node.style = {});
    if (!style.mobile || typeof style.mobile !== 'object') style.mobile = {};
    if (style.mobile[key] === value) return false;
    pushUndo('style:' + id + ':' + key);
    style.mobile[key] = value;
  }
  S.dirty = true;
  scheduleSave();
  scheduleMainPatch();
  renderCards();
  return true;
}

/* "+ Add child" from the inspector: the type must be legal inside the parent
   (child_kinds, else any non-container type) and the parent must be a
   container that has not hit its max_children. The new node carries the
   schema's field defaults; containers start with an empty children list. */
export function addChild(parentId, type) {
  if (parentId == null || !type) return false;
  var found = findBlock(parentId);
  if (!found.block) { setStatus('Add child refused', 'that container is no longer on this page'); return false; }
  if (!isContainerType(found.block.type)) {
    setStatus('Add child refused', String(found.block.type) + ' is not a container');
    return false;
  }
  var legal = childTypesFor(found.block.type);
  if (legal && legal.indexOf(type) < 0) {
    setStatus('Add child refused', String(type) + ' is not allowed inside ' + String(found.block.type));
    return false;
  }
  var maxC = maxChildrenFor(found.block.type);
  var kids = Array.isArray(found.block.children) ? found.block.children : [];
  if (maxC > 0 && kids.length >= maxC) {
    setStatus('Add child refused', 'this ' + String(found.block.type) + ' already holds its maximum of ' + maxC + ' children');
    return false;
  }
  var node = makeDefaultBlock(type);
  if (!node) { setStatus('Add child refused', 'no defaults for type "' + String(type) + '"'); return false; }
  var ok = commit('add-child:' + String(type), function () {
    var f2 = findBlock(parentId);
    if (!f2.block) return;
    if (!Array.isArray(f2.block.children)) f2.block.children = [];
    f2.block.children.push(node);
  }, { patch: 'main' });
  if (!ok) return false;
  S.selectedId = node.id;
  selectIdx(null);
  renderCards();
  renderSidebar();
  bridge.post({ t: 'wb:select', ids: [node.id] });
  fireSelection();
  setStatus('Added', String(type) + ' added inside ' + String(found.block.type) + ' on page "' + S.currentKey + '"');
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
  // findBlock walks children too: a top-level-only scan never matched blocks
  // nested in containers, so their edits silently stopped reaching the canvas
  var want = [];
  for (var i = 0; i < ids.length; i++) {
    var f = findBlock(ids[i]);
    if (f.block && want.indexOf(f.block) < 0) want.push(f.block);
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

/* Move the .selected class without rebuilding the layers list: a full
   renderCards() here would blow away focus and scroll inside the panel on
   every canvas click. Rows carry the block id (nested rows have no idx), so
   the id is the primary match and selectedIdx the legacy fallback. */
export function paintCards() {
  for (var li = 0; li < S.liveCards.length; li++) {
    var c = S.liveCards[li];
    if (!c || !c.root || !c.root.classList) continue;
    var on = (c.id != null)
      ? (String(c.id) === String(S.selectedId))
      : (S.selectedIdx != null && c.idx === S.selectedIdx);
    if (on) c.root.classList.add('selected');
    else c.root.classList.remove('selected');
  }
}

/* ---------- runtime message wiring (called once from main.js) ---------- */

export function init() {
  bridge.on('wb:select', function (msg) { setSelection(msg.ids || []); });
  bridge.on('wb:commit', function (msg) { updateProp(msg.id, msg.field, msg.value); });
  bridge.on('wb:key', function (msg) { handleKey(msg); });
  bridge.on('wb:drop', function (msg) { insertFromDrop(msg); });
  bridge.on('wb:drag-enter', function () {
    setStatus('Dragging', 'the canvas sees your drag — release over the page to drop');
  });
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