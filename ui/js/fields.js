import { mkEl, setAttr, setAttrGet, deepCopy, val, setStatus, slugProblem, isHexColor } from './dom.js';
import { S, markDirty, syncFields, pageKeys, setToFields } from './state.js';
import { uploadFromFile } from './upload.js';

export function watch(node, fn) {
  var run = function () { try { fn(); } catch (e) { setStatus('UI error', String(e)); } markDirty(); };
  node.addEventListener('input', run);
  node.addEventListener('change', run);
}
export function ceDiv() {
  var d = mkEl('div', 'field');
  setAttr(d, 'contenteditable', 'true');
  return d;
}
export function makeSelect(cls, opts) {
  var s = mkEl('select', 'field ' + cls);
  for (var i = 0; i < opts.length; i++) {
    var o = mkEl('option');
    setAttr(o, 'value', String(opts[i][0]));
    o.textContent = String(opts[i][1]);
    s.appendChild(o);
  }
  return s;
}
export function makeTextField(card, obj, key, labelText, hint) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = labelText + (hint ? ' ' + hint : '');
  var f = ceDiv();
  f.innerText = String(obj[key] == null ? '' : obj[key]);
  var commit = function () { obj[key] = val(f); };
  card.uiFields.push(commit);
  watch(f, commit);
  f.addEventListener('keydown', function (e) {
    var k = e.key;
    if (k === undefined || k === null) return;
    if (k.length === 1 || k === 'Backspace' || k === 'Delete' || k === 'Enter') { commit(); markDirty(); }
  });
  return [lab, f];
}
export function makeTextarea(card, obj, key, labelText) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = labelText;
  var ta = mkEl('textarea', 'field ta-' + key);
  ta.value = String(obj[key] == null ? '' : obj[key]);
  var commit = function () { obj[key] = ta.value; };
  card.uiFields.push(commit);
  watch(ta, commit);
  return [lab, ta];
}
export function makeSelectField(card, obj, key, opts, labelText, numeric) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = labelText;
  var s = makeSelect('', opts);
  var cur = String(obj[key] == null ? opts[0][0] : obj[key]);
  var found = false;
  for (var i = 0; i < s.options.length; i++) {
    if (s.options[i].value === cur) { s.selectedIndex = i; found = true; }
  }
  if (!found) s.selectedIndex = 0;
  var commit = function () {
    var v = val(s);
    obj[key] = numeric ? Number(v) : v;
  };
  card.uiFields.push(commit);
  watch(s, commit);
  return [lab, s];
}
export function makeTextFieldInput(card, obj, key, labelText, datalistId) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = labelText;
  var inp = mkEl('input', 'field ta-' + key);
  setAttr(inp, 'type', 'text');
  if (datalistId) setAttr(inp, 'list', datalistId);
  inp.value = String(obj[key] == null ? '' : obj[key]);
  var commit = function () { obj[key] = val(inp); };
  card.uiFields.push(commit);
  watch(inp, commit);
  return [lab, inp];
}
export function makeBoolField(card, obj, key, labelText) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = labelText;
  var cb = mkEl('input', 'field ta-' + key);
  setAttr(cb, 'type', 'checkbox');
  cb.checked = !!obj[key];
  var commit = function () { obj[key] = !!cb.checked; };
  card.uiFields.push(commit);
  watch(cb, commit);
  return [lab, cb];
}
export function makeHexField(card, obj, key, labelText) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = labelText;
  var inp = mkEl('input', 'field ta-hex');
  setAttr(inp, 'type', 'text');
  inp.value = String(obj[key] == null ? '' : obj[key]);
  var commit = function () {
    var v = val(inp).trim();
    if (!isHexColor(v)) {
      if (v !== '') {
        card.note.textContent = 'Hex refused: use #abc or #aabbcc — the last good value (' + String(obj[key]) + ') is kept.';
        S.pendingNotes[card.idx] = card.note.textContent;
      }
      return;
    }
    obj[key] = v;
  };
  card.uiFields.push(commit);
  watch(inp, commit);
  return [lab, inp];
}
export function makeSlugField(card, obj, key, labelText, allowEmpty) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = labelText;
  var inp = mkEl('input', 'field ta-' + key);
  setAttr(inp, 'type', 'text');
  inp.value = String(obj[key] == null ? '' : obj[key]);
  var commit = function () {
    var v = val(inp).trim();
    if (v === '') {
      if (allowEmpty) { if (key in obj) delete obj[key]; return; }
      card.note.textContent = 'Anchor name must not be empty — kept the previous name.';
      S.pendingNotes[card.idx] = card.note.textContent;
      return;
    }
    var prob = slugProblem(v);
    if (prob) {
      card.note.textContent = 'Anchor name refused: ' + prob;
      S.pendingNotes[card.idx] = card.note.textContent;
      setStatus('Anchor name refused', prob);
      return;
    }
    obj[key] = v;
  };
  card.uiFields.push(commit);
  watch(inp, commit);
  return [lab, inp];
}
export function makeUploadBox(card, idx, target) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = target === 'assets'
    ? 'or drag a new file here (uploads and joins this gallery)'
    : 'or drag a new file here (uploads straight away)';
  var inp = mkEl('input', 'field upload-box');
  setAttr(inp, 'type', 'file');
  setAttr(inp, 'data-card', String(idx));
  setAttr(inp, 'data-idx', String(idx));
  card.uploadBox = inp;
  card.uploadTarget = target || 'block';
  inp.addEventListener('change', function () { uploadFromFile(card); });
  return [lab, inp];
}

export function makeRows(card, obj, key, spec, addDefault, rowWord) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = key + ' (repeatable)';
  var wrap = mkEl('div', 'rows-wrap ' + key);
  card.rowCommits = [];

  function redraw() {
    wrap.innerHTML = '';
    card.rowCommits = [];
    if (!Array.isArray(obj[key])) obj[key] = [];
    var arr = obj[key];
    for (var i = 0; i < arr.length; i++) {
      if (!arr[i] || typeof arr[i] !== 'object') arr[i] = {};
      var rw = mkEl('div', 'row');
      setAttr(rw, 'data-rowidx', String(i));
      var felMap = [];
      for (var si = 0; si < spec.length; si++) {
        var fk = spec[si];
        var rl = mkEl('span', 'row-label');
        rl.textContent = fk + ':';
        var fel = mkEl('div', 'row-field');
        setAttr(fel, 'contenteditable', 'true');
        setAttr(fel, 'data-rfk', fk);
        fel.innerText = String(arr[i][fk] == null ? '' : arr[i][fk]);
        rw.appendChild(rl);
        rw.appendChild(fel);
        felMap.push(fel);
      }
      var commit = function () { rowCommit(rw, obj, key, spec); };
      card.rowCommits.push(commit);
      for (var mi = 0; mi < felMap.length; mi++) watch(felMap[mi], commit);
      var rm = mkEl('button', 'row-remove');
      rm.textContent = 'remove';
      rm.addEventListener('click', function () {
        syncFields();
        var a2 = obj[key];
        var at = Number(setAttrGet(rw, 'data-rowidx'));
        if (!isNaN(at) && at >= 0 && at < a2.length) {
          a2.splice(at, 1);
          S.dirty = true; markDirty();
        }
        redraw();
      });
      rw.appendChild(rm);
      wrap.appendChild(rw);
    }
    var add = mkEl('button', 'rows-add ' + key);
    add.textContent = '+ add ' + rowWord;
    add.addEventListener('click', function () {
      syncFields();
      obj[key].push(deepCopy(addDefault));
      S.dirty = true; markDirty();
      redraw();
    });
    wrap.appendChild(add);
  }
  redraw();
  return [lab, wrap];
}
export function rowCommit(rw, obj, key, spec) {
  if (!Array.isArray(obj[key])) return;
  var i = Number(setAttrGet(rw, 'data-rowidx'));
  if (isNaN(i) || i < 0 || i >= obj[key].length) return;
  var o = obj[key][i];
  for (var si = 0; si < spec.length; si++) {
    var fk = spec[si];
    var fel = rw.querySelector('[data-rfk="' + fk + '"]');
    if (!fel) continue;
    var v = val(fel);
    var cur = o[fk];
    if ((cur == null && v === '') || cur === v) continue;
    o[fk] = v;
  }
}

/* string arrays (box lines, list items) */
export function stringRowCommit(fel, arr, i) {
  if (i < 0 || i >= arr.length) return;
  arr[i] = val(fel);
}
export function makeStringRows(card, obj, key, blankText, rowWord) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = key + ' (repeatable)';
  var wrap = mkEl('div', 'rows-wrap ' + key);

  function redraw() {
    wrap.innerHTML = '';
    card.rowCommits = [];
    if (!Array.isArray(obj[key])) obj[key] = [];
    var arr = obj[key];
    for (var i = 0; i < arr.length; i++) {
      if (arr[i] == null || typeof arr[i] !== 'string') arr[i] = String(arr[i] == null ? '' : arr[i]);
      var rw = mkEl('div', 'row');
      setAttr(rw, 'data-rowidx', String(i));
      var rl = mkEl('span', 'row-label');
      rl.textContent = rowWord + ':';
      var fel = mkEl('div', 'row-field');
      setAttr(fel, 'contenteditable', 'true');
      setAttr(fel, 'data-rowidx', String(i));
      fel.innerText = String(arr[i]);
      rw.appendChild(rl);
      rw.appendChild(fel);
      var commit = function () { stringRowCommit(fel, arr, i); };
      card.rowCommits.push(commit);
      watch(fel, commit);
      var rm = mkEl('button', 'row-remove');
      rm.textContent = 'remove';
      rm.addEventListener('click', function () {
        syncFields();
        var at = Number(setAttrGet(rw, 'data-rowidx'));
        if (!isNaN(at) && at >= 0 && at < arr.length) {
          arr.splice(at, 1);
          S.dirty = true; markDirty();
        }
        redraw();
      });
      rw.appendChild(rm);
      wrap.appendChild(rw);
    }
    var add = mkEl('button', 'rows-add ' + key);
    add.textContent = '+ add ' + rowWord;
    add.addEventListener('click', function () {
      syncFields();
      obj[key].push(blankText);
      S.dirty = true; markDirty();
      redraw();
    });
    wrap.appendChild(add);
  }
  redraw();
  return [lab, wrap];
}

/* gallery assets: name rows fed by the asset datalist + the upload flow */
var assetRowSeq = 0;
export function makeAssetRows(card, obj, key) {
  var lab = mkEl('span', 'field-label');
  lab.textContent = 'assets (names from the asset list, repeatable)';
  var wrap = mkEl('div', 'rows-wrap ' + key);
  var liveInputs = [];
  assetRowSeq += 1;
  var rowBase = 'g' + assetRowSeq;

  function commitAssets() {
    if (!Array.isArray(obj[key])) obj[key] = [];
    var out = [];
    for (var q = 0; q < liveInputs.length; q++) {
      var v = val(liveInputs[q]).trim();
      if (v !== '') out.push(v);
    }
    obj[key] = out;
  }

  function redraw() {
    wrap.innerHTML = '';
    liveInputs = [];
    if (!Array.isArray(obj[key])) obj[key] = [];
    var arr = obj[key];
    for (var i = 0; i < arr.length; i++) {
      if (arr[i] == null || typeof arr[i] !== 'string') arr[i] = String(arr[i] == null ? '' : arr[i]);
      var rw = mkEl('div', 'row');
      setAttr(rw, 'data-rowidx', String(i));
      var rl = mkEl('span', 'row-label');
      rl.textContent = 'asset:';
      var inp = mkEl('input', 'row-field ta-asset');
      setAttr(inp, 'type', 'text');
      setAttr(inp, 'list', 'asset-options');
      inp.value = String(arr[i]);
      rw.appendChild(rl);
      rw.appendChild(inp);
      watch(inp, commitAssets);
      var rm = mkEl('button', 'row-remove');
      rm.textContent = 'remove';
      rm.addEventListener('click', function () {
        syncFields();
        var at = Number(setAttrGet(rw, 'data-rowidx'));
        if (!isNaN(at) && at >= 0 && at < arr.length) {
          arr.splice(at, 1);
          S.dirty = true; markDirty();
        }
        redraw();
      });
      rw.appendChild(rm);
      wrap.appendChild(rw);
      liveInputs.push(inp);
    }
    var add = mkEl('button', 'rows-add ' + key);
    add.textContent = '+ add asset';
    add.addEventListener('click', function () {
      syncFields();
      obj[key].push('');
      S.dirty = true; markDirty();
      redraw();
    });
    wrap.appendChild(add);
  }
  redraw();
  return [lab, wrap];
}

/* target fields shared by button + image_button blocks (optional page anchor) */
export function addTargetFields(card, block, labelEl) {
  var labMode = mkEl('span', 'field-label');
  labMode.textContent = 'link target — choose one: page key (datalist lists pages), or URL:';
  var modeSel = makeSelect('', [['page', 'to page key'], ['url', 'external URL']]);
  var toIn = mkEl('input', 'field ta-to');
  setAttr(toIn, 'type', 'text');
  setAttr(toIn, 'list', 'page-options');
  toIn.value = (typeof block.to === 'string') ? block.to : '';
  var urlIn = mkEl('input', 'field ta-url');
  setAttr(urlIn, 'type', 'text');
  urlIn.value = (typeof block.url === 'string') ? block.url : '';
  var ntLab = mkEl('span', 'field-label');
  ntLab.textContent = 'new tab (url mode only)';
  var nt = mkEl('input', 'field ta-newtab');
  setAttr(nt, 'type', 'checkbox');
  nt.checked = !!block.newtab;
  var anLab = mkEl('span', 'field-label');
  anLab.textContent = 'jump to anchor on the page (optional, slug):';
  var anIn = mkEl('input', 'field ta-anchor');
  setAttr(anIn, 'type', 'text');
  anIn.value = (typeof block.anchor === 'string') ? block.anchor : '';

  var commit = function () {
    var mode = val(modeSel);
    var label = (labelEl != null) ? val(labelEl) : String(block.label == null ? '' : block.label);
    if (mode === 'page') {
      var key = val(toIn).trim();
      if (pageKeys().indexOf(key) >= 0) setToFields(block, { label: label, to: key });
    } else if (mode === 'url') {
      var u = val(urlIn).trim();
      if (u !== '') setToFields(block, { label: label, url: u, newtab: nt.checked });
    }
    var av = val(anIn).trim();
    if (av !== '' && !slugProblem(av)) block.anchor = av;
    else if (av === '' && 'anchor' in block) delete block.anchor;
  };
  card.uiFields.push(commit);
  watch(modeSel, commit);
  watch(toIn, commit);
  watch(urlIn, commit);
  watch(nt, commit);
  watch(anIn, commit);
  return [labMode, modeSel, toIn, urlIn, ntLab, nt, anLab, anIn];
}

export function appendGroup(container, nodes) {
  for (var i = 0; i < nodes.length; i++) if (nodes[i]) container.appendChild(nodes[i]);
}