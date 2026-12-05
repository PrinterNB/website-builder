import { mkEl, setAttr, deepCopy, CARD_AREA } from './dom.js';
import { iconNode, knownTypes } from './icons.js';
import { newBlockId } from './state.js';
import { S, currentPage, markDirty, syncFields } from './state.js';
import { commit, paintCards, scheduleBlockPatch } from '../canvas/controller.js';
import * as bridge from '../canvas/bridge.js';
import {
  watch, makeTextField, makeTextarea, makeSelectField, makeTextFieldInput,
  makeBoolField, makeHexField, makeSlugField, makeUploadBox, makeRows,
  makeStringRows, makeAssetRows, addTargetFields, appendGroup,
} from './fields.js';

/* ---------- 3. block cards ---------- */

export function buildCard(pg, block, idx) {
  var type = (typeof block.type === 'string') ? block.type : 'unknown';
  var root = mkEl('div', 'card' + (type === 'custom_html' ? ' custom-html' : ''));
  setAttr(root, 'data-block', type);
  setAttr(root, 'draggable', 'true');

  var top = mkEl('header', 'card-top');
  var chip = mkEl('strong', 'type-chip');
  chip.appendChild(iconNode((knownTypes().indexOf(type) >= 0) ? type : 'design'));
  chip.appendChild(document.createTextNode((knownTypes().indexOf(type) >= 0) ? type : '(unsupported block)'));
  top.appendChild(chip);
  if (type === 'custom_html') {
    var raw = mkEl('span', 'raw-tag');
    raw.textContent = 'RAW — pasted HTML is not escaped';
    top.appendChild(raw);
  }
  var idxTag = mkEl('span', 'card-idx');
  idxTag.textContent = '#' + (idx + 1);
  top.appendChild(idxTag);
  var group = mkEl('div', 'card-ctrl-group');
  var delBtn = mkEl('button', 'card-ctrl delete-btn');
  delBtn.textContent = 'Delete';
  var dupBtn = mkEl('button', 'card-ctrl duplicate-btn');
  dupBtn.textContent = 'Duplicate';
  var upBtn = mkEl('button', 'card-ctrl move-btn up-btn');
  upBtn.textContent = 'up';
  var dnBtn = mkEl('button', 'card-ctrl move-btn down-btn');
  dnBtn.textContent = 'down';
  group.appendChild(delBtn);
  group.appendChild(dupBtn);
  group.appendChild(upBtn);
  group.appendChild(dnBtn);
  top.appendChild(group);
  root.appendChild(top);

  var note = mkEl('div', 'card-note');
  note.textContent = S.pendingNotes[idx] || '';
  root.appendChild(note);

  var card = { root: root, uiFields: [], rowCommits: [], idx: idx, block: block,
               note: note, uploadBox: null, uploadTarget: 'block' };
  /* v2 nodes keep their fields in props; fall back to an empty props view so
     malformed blocks stay editable rather than throwing. */
  var props = (block.props && typeof block.props === 'object') ? block.props : (block.props = {});

  if (type === 'heading') {
    var h = makeTextField(card, props, 'text', 'text:', null);
    appendGroup(root, h);
    var lv = makeSelectField(card, props, 'level', [['1', '1 (H1)'], ['2', '2 (H2)'], ['3', '3 (H3)']], 'level:', true);
    appendGroup(root, lv);
  } else if (type === 'paragraph') {
    var p = makeTextField(card, props, 'text', 'text:',
      '**bold** *italic* [label](to:key) [label](https://url)');
    appendGroup(root, p);
  } else if (type === 'image') {
    var a = makeTextFieldInput(card, props, 'asset', 'asset:', 'asset-options');
    appendGroup(root, a);
    var alt = makeTextField(card, props, 'alt', 'alt text:', null);
    appendGroup(root, alt);
    var w = makeSelectField(card, props, 'width', [['small', 'small'], ['medium', 'medium'], ['wide', 'wide'], ['full', 'full']], 'width:', false);
    appendGroup(root, w);
    var al = makeSelectField(card, props, 'align', [['left', 'left'], ['center', 'center'], ['right', 'right']], 'align:', false);
    appendGroup(root, al);
    var cp = makeTextField(card, props, 'caption', 'caption:', null);
    appendGroup(root, cp);
    var ub = makeUploadBox(card, idx, 'block');
    appendGroup(root, ub);
  } else if (type === 'button') {
    var lb = makeTextField(card, props, 'label', 'label:', null);
    appendGroup(root, lb);
    var st = makeSelectField(card, props, 'style', [['pill', 'pill'], ['box', 'box']], 'style:', false);
    appendGroup(root, st);
    appendGroup(root, addTargetFields(card, props, lb[1]));
  } else if (type === 'image_button') {
    var ib = makeTextFieldInput(card, props, 'asset', 'asset:', 'asset-options');
    appendGroup(root, ib);
    var ia = makeTextField(card, props, 'alt', 'alt text:', null);
    appendGroup(root, ia);
    var il = makeTextField(card, props, 'label', 'label:', null);
    appendGroup(root, il);
    var iw = makeSelectField(card, props, 'width', [['small', 'small'], ['medium', 'medium'], ['wide', 'wide']], 'width:', false);
    appendGroup(root, iw);
    var ish = makeSelectField(card, props, 'shape', [['square', 'square'], ['rounded', 'rounded']], 'shape:', false);
    appendGroup(root, ish);
    appendGroup(root, addTargetFields(card, props, il[1]));
    var iub = makeUploadBox(card, idx, 'block');
    appendGroup(root, iub);
  } else if (type === 'strip') {
    var sx = makeTextField(card, props, 'text', 'banner text:', '**bold** *italic* [label](to:key)');
    appendGroup(root, sx);
    var sbg = makeHexField(card, props, 'bg', 'banner background hex:');
    appendGroup(root, sbg);
    var sa = makeSelectField(card, props, 'align', [['left', 'left'], ['center', 'center'], ['right', 'right']], 'align:', false);
    appendGroup(root, sa);
    var sh = makeSelectField(card, props, 'height', [['low', 'low'], ['medium', 'medium'], ['tall', 'tall']], 'height:', false);
    appendGroup(root, sh);
  } else if (type === 'gallery') {
    var ga = makeAssetRows(card, props, 'assets');
    appendGroup(root, ga);
    var gc = makeSelectField(card, props, 'columns', [['2', '2'], ['3', '3'], ['4', '4']], 'columns:', true);
    appendGroup(root, gc);
    var gc2 = makeTextField(card, props, 'caption', 'caption:', null);
    appendGroup(root, gc2);
    var gub = makeUploadBox(card, idx, 'assets');
    appendGroup(root, gub);
  } else if (type === 'box') {
    var bv = makeSelectField(card, props, 'variant', [['outline', 'outline'], ['filled', 'filled'], ['soft', 'soft']], 'variant:', false);
    appendGroup(root, bv);
    var bt = makeTextField(card, props, 'title', 'title:', null);
    appendGroup(root, bt);
    var bl = makeStringRows(card, props, 'lines', '', 'line');
    appendGroup(root, bl);
  } else if (type === 'list') {
    var lo = makeBoolField(card, props, 'ordered', 'ordered? (numbered list)');
    appendGroup(root, lo);
    var li2 = makeStringRows(card, props, 'items', '', 'item');
    appendGroup(root, li2);
  } else if (type === 'video') {
    var vu = makeTextField(card, props, 'url', 'url (YouTube / Vimeo / any link):', null);
    appendGroup(root, vu);
    var vt = makeTextField(card, props, 'title', 'title:', null);
    appendGroup(root, vt);
  } else if (type === 'anchor') {
    var an = makeSlugField(card, props, 'name', 'anchor name (buttons jump here):', false);
    appendGroup(root, an);
    var anNote = mkEl('div', 'card-note');
    anNote.textContent = 'Anchored point on this page — a button with anchor "' + String(props.name == null ? '' : props.name) + '" jumps here.';
    root.appendChild(anNote);
  } else if (type === 'divider') {
    var dnote = mkEl('div', 'card-note');
    dnote.textContent = 'no fields — just a rule';
    root.appendChild(dnote);
  } else if (type === 'quote') {
    var q = makeTextField(card, props, 'text', 'quote text:', null);
    appendGroup(root, q);
    var at = makeTextField(card, props, 'attribution', 'attribution:', null);
    appendGroup(root, at);
  } else if (type === 'contact_card') {
    var rc = makeRows(card, props, 'lines', ['label', 'value', 'url'], { label: '', value: '', url: '' }, 'line');
    appendGroup(root, rc);
  } else if (type === 'social_links') {
    var rs = makeRows(card, props, 'items', ['network', 'url', 'label'], { network: '', url: '', label: '' }, 'item');
    appendGroup(root, rs);
  } else if (type === 'custom_html') {
    var hh = makeTextarea(card, props, 'html', 'html (RAW):');
    appendGroup(root, hh);
    var cc = makeTextarea(card, props, 'css', 'css (RAW):');
    appendGroup(root, cc);
  } else {
    var un = mkEl('div', 'card-note err');
    un.textContent = 'Unknown block type — edit the raw JSON below; the save keeps it verbatim unless you change it.';
    root.appendChild(un);
    var ta = mkEl('textarea', 'field ta-raw');
    ta.value = JSON.stringify(props, null, 2);
    var commitRaw = function () {
      try {
        var parsed = JSON.parse(ta.value);
        if (!parsed || typeof parsed !== 'object') throw new Error('raw JSON must be an object');
        var keys = [];
        for (var k in props) keys.push(k);
        for (var ki = 0; ki < keys.length; ki++) delete props[keys[ki]];
        for (var pk in parsed) {
          if (pk === 'id' || pk === 'type' || pk === 'children' || pk === 'style' || pk === 'props') continue;
          props[pk] = parsed[pk];
        }
      } catch (e) {
        card.note.textContent = 'Raw JSON edit kept: parse error — not applied. (' + String(e) + ')';
        S.pendingNotes[idx] = card.note.textContent;
      }
    };
    card.uiFields.push(commitRaw);
    watch(ta, commitRaw);
    var lab = mkEl('span', 'field-label');
    lab.textContent = 'raw JSON:';
    root.appendChild(lab);
    root.appendChild(ta);
  }

  /* Every field commit that actually changed this block's props earns the
     canvas a patched copy within 120 ms. Compared before/after so a field that
     refused the edit (bad hex, empty key) costs nothing. */
  var bid = (typeof block.id === 'string') ? block.id : null;
  if (bid) {
    wrapPatches(card, bid);
  }

  delBtn.addEventListener('click', function () {
    syncFields();
    if (!block.id) return;
    commit('delete', function () {
      var arr = pg.blocks;
      var at = indexOfBlock(pg, block);
      if (at >= 0) arr.splice(at, 1);
      if (S.selectedIdx === at) S.selectedIdx = null;
    }, { patch: 'main' });
    S.selectedId = null;
    renderCards();
  });
  dupBtn.addEventListener('click', function () {
    syncFields();
    if (!block.id) return;
    var dupId = newBlockId();
    commit('duplicate', function () {
      var arr2 = pg.blocks;
      var at = indexOfBlock(pg, block);
      if (at < 0) return;
      var dup = deepCopy(arr2[at]);
      if (dup && typeof dup === 'object') dup.id = dupId;
      arr2.splice(at + 1, 0, dup);
      S.selectedIdx = at + 1;
    }, { patch: 'main' });
    S.selectedId = dupId;
    renderCards();
  });
  function addMoveHandler(btn, dir) {
    btn.addEventListener('click', function () { moveBlock(idx, idx + dir); });
  }
  addMoveHandler(upBtn, -1);
  addMoveHandler(dnBtn, 1);

  root.addEventListener('click', function () {
    S.selectedIdx = idx;
    S.selectedId = (typeof block.id === 'string') ? block.id : null;
    if (S.selectedId) bridge.post({ t: 'wb:select', ids: [S.selectedId] });
    paintCards();
  });
  return card;
}

function indexOfBlock(pg, block) {
  for (var i = 0; i < pg.blocks.length; i++) if (pg.blocks[i] === block) return i;
  return -1;
}

/* Wrap this card's commit callbacks so a props change reaches the canvas. */
function wrapPatches(card, id) {
  function wrapOne(fn) {
    if (typeof fn !== 'function') return fn;
    var wrapped = function () {
      var before = JSON.stringify(card.block.props);
      fn();
      if (JSON.stringify(card.block.props) !== before) scheduleBlockPatch(id);
    };
    return wrapped;
  }
  for (var i = 0; i < card.uiFields.length; i++) card.uiFields[i] = wrapOne(card.uiFields[i]);
  for (var r = 0; r < card.rowCommits.length; r++) card.rowCommits[r] = wrapOne(card.rowCommits[r]);
}

export function renderCards() {
  if (!CARD_AREA) return;
  CARD_AREA.innerHTML = '';
  S.liveCards = [];
  S.dragFrom = null;
  S.dragHover = null;
  var pg = currentPage();
  if (!pg) return;
  for (var i = 0; i < pg.blocks.length; i++) {
    var block = pg.blocks[i];
    if (!block || typeof block !== 'object') block = { type: 'unknown', note: 'missing block' };
    pg.blocks[i] = block;
    var card = buildCard(pg, block, i);
    S.liveCards.push(card);
    CARD_AREA.appendChild(card.root);
  }
  for (var li = 0; li < S.liveCards.length; li++) {
    var c = S.liveCards[li];
    c.note.textContent = S.pendingNotes[c.idx] || '';
  }
  paintCards();
}

export function findCardUI(node) {
  if (!node) return null;
  for (var i = 0; i < S.liveCards.length; i++) {
    var c = S.liveCards[i];
    if (c.root === node || c.root.contains(node)) return c;
  }
  return null;
}

/* Signature kept for the sidebar arrows and the arrow-key handler: from/to are
   positions in the CURRENT order. The controller does the splice so the move is
   undoable and the canvas gets a patched page. */
export function moveBlock(from, to) {
  var pg = currentPage();
  if (!pg) return;
  var arr = pg.blocks;
  if (from < 0 || to < 0 || from >= arr.length || to >= arr.length || from === to) return;
  syncFields();
  var block = arr[from];
  var id = (block && typeof block === 'object' && typeof block.id === 'string') ? block.id : null;
  var target = (to > from) ? to - 1 : to;   // index among the blocks that survive the splice-out
  if (id) {
    commit('move', function () {
      var a2 = pg.blocks;
      var at = indexOfBlock(pg, block);
      if (at < 0) return;
      var moved = a2.splice(at, 1)[0];
      a2.splice(target, 0, moved);
      S.selectedIdx = target;
    }, { patch: 'main' });
    S.selectedId = id;
    if (bridge.isReady()) bridge.post({ t: 'wb:select', ids: [id] });
  } else {
    var moved2 = arr.splice(from, 1)[0];
    arr.splice(to, 0, moved2);
    S.selectedIdx = to;
    S.dirty = true; markDirty();
  }
  renderCards();
}

document.addEventListener('keydown', function (e) {
  if (S.selectedIdx == null || !S.model) return;
  if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
  var ae = document.activeElement;
  if (ae && ae.isContentEditable) return;
  var pg = currentPage();
  if (!pg) return;
  var target = S.selectedIdx + (e.key === 'ArrowDown' ? 1 : -1);
  if (target < 0 || target >= pg.blocks.length) return;
  e.preventDefault();
  moveBlock(S.selectedIdx, target);
});

document.addEventListener('dragstart', function (e) {
  var c = findCardUI(e.target);
  if (c) { S.dragFrom = c.idx; S.dragHover = null; }
});
document.addEventListener('dragover', function (e) {
  if (S.dragFrom == null) return;
  var c = findCardUI(e.target);
  if (c) S.dragHover = c.idx;
});
document.addEventListener('dragend', function (e) {
  if (S.dragFrom != null && S.dragHover != null && S.dragHover !== S.dragFrom) moveBlock(S.dragFrom, S.dragHover);
  S.dragFrom = null;
  S.dragHover = null;
});