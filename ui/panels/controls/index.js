import { mkEl, setAttr, val, deepCopy, isHexColor, slugProblem, setStatus } from '../../js/dom.js';
import { S, markDirty, pageKeys } from '../../js/state.js';
import { csrfToken } from '../../js/api.js';
import { refreshAssetOptions } from '../../js/pages.js';

/* ---------- schema-driven field controls ---------- */

/* One builder per field kind the server can emit (registry/spec.py
   FIELD_KINDS). KINDS lists every kind so tests can verify the map covers
   them all; buildControl dispatches on field.kind and degrades an unknown
   kind to the plain text builder. */
export var KINDS = ['text', 'richtext', 'textarea', 'enum', 'int', 'number', 'bool',
                    'color', 'slug', 'url', 'asset', 'asset_list', 'strings', 'objects',
                    'link', 'raw_html', 'raw_css', 'json'];

/* A builder hands this to onChange to mean "delete the prop" -- the host
   turns it into controller.removeProp instead of a null write. */
export var REMOVE = { wxbRemove: true };

/* Option value that means "no value" for enums whose default is null. */
var NONE_TOKEN = '__unset__';

/* ---------- shared helpers (moved here from the deleted fields.js) ---------- */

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
  var s = mkEl('select', 'field' + (cls ? ' ' + cls : ''));
  for (var i = 0; i < opts.length; i++) {
    var o = mkEl('option');
    setAttr(o, 'value', String(opts[i][0]));
    o.textContent = String(opts[i][1]);
    s.appendChild(o);
  }
  return s;
}

/* ---------- builder plumbing ---------- */

/* live: commit on every keystroke (text-ish fields); commit-on-blur for
   pickers, numbers and anything that validates, so a half-typed value is
   never written to the model. */
function bindLive(el, fn) {
  el.addEventListener('input', fn);
  el.addEventListener('change', fn);
}
function bindCommit(el, fn) {
  el.addEventListener('change', fn);
}

function str(v) { return (v == null) ? '' : String(v); }

function fldWrap(field) {
  var w = mkEl('div', 'fld');
  setAttr(w, 'data-fld', String(field && field.key != null ? field.key : ''));
  setAttr(w, 'data-kind', String(field && field.kind != null ? field.kind : ''));
  var lab = mkEl('span', 'fld-label');
  lab.textContent = String((field && (field.label || field.key)) || '');
  if (field && field.danger) {
    var badge = mkEl('span', 'fld-badge');
    badge.textContent = 'RAW';
    lab.appendChild(badge);
  }
  w.appendChild(lab);
  return w;
}
function fldHelp(w, field) {
  if (field && field.help) w.appendChild(mkEl('span', 'fld-help', String(field.help)));
  return w;
}
function fldNote(w) {
  var n = mkEl('span', 'fld-note');
  n.style.display = 'none';
  w.appendChild(n);
  return n;
}
function showNote(n, msg) { n.textContent = String(msg); n.style.display = ''; }
function hideNote(n) { n.textContent = ''; n.style.display = 'none'; }

function textField(type, value) {
  var el = mkEl('input', 'field');
  setAttr(el, 'type', type || 'text');
  el.value = str(value);
  return el;
}
function areaField(value, rows) {
  var ta = mkEl('textarea', 'field');
  ta.value = str(value);
  ta.rows = rows || 4;
  return ta;
}
function rowRemoveBtn() {
  var rm = mkEl('button', 'card-ctrl row-remove');
  rm.textContent = 'remove';
  return rm;
}
function rowsAddBtn(word) {
  var add = mkEl('button', 'card-ctrl rows-add');
  add.textContent = '+ add ' + word;
  return add;
}

/* ---------- upload (asset + asset_list) ---------- */

/* POST the raw file body with the CSRF token, exactly like the old
   upload.js: the server answers {ok, asset} and the name joins model.assets
   so validation accepts it. */
async function uploadAsset(file, onDone, noteEl) {
  if (!file) return;
  hideNote(noteEl);
  try {
    var r = await fetch('/api/upload?name=' + encodeURIComponent(file.name), {
      method: 'POST',
      headers: { 'X-WXB-Token': csrfToken() },
      body: file
    });
    var j = null;
    try { j = await r.json(); } catch (e) { /* non-JSON answer */ }
    if (r.status !== 200 || !j || j.ok !== true) throw new Error('HTTP ' + r.status);
    var name = (j.asset && String(j.asset)) || String(file.name);
    if (S.model && S.model.assets && typeof S.model.assets === 'object') {
      S.model.assets[name] = { uploaded: new Date().toISOString(), bytes: file.size };
    }
    S.uploadedNames[name] = true;
    S.uploadedNames[String(file.name)] = true;
    refreshAssetOptions();
    onDone(name);
  } catch (err) {
    showNote(noteEl, 'Upload failed: ' + String(err));
  }
}

/* A small button + hidden file input; the host sets __onAsset(name) to react
   to a successful upload (set the value, emit the change). */
function uploadBtn(noteEl) {
  var b = mkEl('button', 'card-ctrl fld-upload');
  b.textContent = 'upload';
  b.title = 'Upload a new file and use it here';
  var fi = mkEl('input', 'fld-file');
  setAttr(fi, 'type', 'file');
  fi.style.display = 'none';
  b.addEventListener('click', function () {
    if (fi.click) fi.click();
  });
  fi.addEventListener('change', function () {
    var f = (fi.files && fi.files.length) ? fi.files[0] : null;
    fi.value = '';   // so picking the same file again fires change
    uploadAsset(f, function (name) { if (b.__onAsset) b.__onAsset(name); }, noteEl);
  });
  b.__fileInput = fi;
  return b;
}

/* ---------- one builder per kind ---------- */

function buildText(field, value, onChange) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var el;
  if (field.md) { el = areaField(value, 3); }        // markdown-ish text -> textarea
  else { el = textField('text', value); }
  bindLive(el, function () { onChange(el.value); });
  w.appendChild(el);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== el) { el.value = str(v); hideNote(note); }
  };
  return w;
}

function buildRichtext(field, value, onChange) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var ta = areaField(value, 4);
  bindLive(ta, function () { onChange(ta.value); });
  w.appendChild(ta);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== ta) { ta.value = str(v); hideNote(note); }
  };
  return w;
}

function buildTextarea(field, value, onChange) {
  var w = fldWrap(field);
  var ta = areaField(value, 4);
  bindLive(ta, function () { onChange(ta.value); });
  w.appendChild(ta);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== ta) ta.value = str(v);
  };
  return w;
}

function buildEnum(field, value, onChange) {
  var w = fldWrap(field);
  var opts = (field && Array.isArray(field.options)) ? field.options : [];
  var sel = mkEl('select', 'field');
  if (field && field.default == null) {
    var nb = mkEl('option');
    setAttr(nb, 'value', NONE_TOKEN);
    nb.textContent = '(default)';
    sel.appendChild(nb);
  }
  for (var i = 0; i < opts.length; i++) {
    var o = mkEl('option');
    setAttr(o, 'value', String(opts[i][0]));
    o.textContent = String(opts[i][1] != null ? opts[i][1] : opts[i][0]);
    sel.appendChild(o);
  }
  var cur = (value == null || value === '') ? NONE_TOKEN : String(value);
  var found = false;
  for (var j = 0; j < sel.options.length; j++) {
    if (sel.options[j].getAttribute('value') === cur) { sel.selectedIndex = j; found = true; }
  }
  if (!found) sel.selectedIndex = 0;
  bindCommit(sel, function () {
    var v = val(sel);
    if (v === NONE_TOKEN || v === '') { onChange(null); return; }
    /* numeric options stay numeric (columns count, heading level, ...) */
    for (var k = 0; k < opts.length; k++) {
      if (String(opts[k][0]) === v && typeof opts[k][0] === 'number') { onChange(Number(v)); return; }
    }
    onChange(v);
  });
  w.appendChild(sel);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement === sel) return;
    var cv = (v == null || v === '') ? NONE_TOKEN : String(v);
    for (var j2 = 0; j2 < sel.options.length; j2++) {
      if (sel.options[j2].getAttribute('value') === cv) { sel.selectedIndex = j2; return; }
    }
  };
  return w;
}

function buildNumber(field, value, onChange, round) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var el = textField('number', value);
  if (field && field.min != null) setAttr(el, 'min', String(field.min));
  if (field && field.max != null) setAttr(el, 'max', String(field.max));
  bindCommit(el, function () {
    var raw = el.value;
    if (raw === '') { onChange(null); return; }
    var n = Number(raw);
    if (!isFinite(n)) { showNote(note, 'Not a number — kept the last good value.'); return; }
    if (round) n = Math.round(n);
    if (field && field.min != null) n = Math.max(Number(field.min), n);
    if (field && field.max != null) n = Math.min(Number(field.max), n);
    el.value = String(n);
    hideNote(note);
    onChange(n);
  });
  w.appendChild(el);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== el) el.value = (v == null) ? '' : String(v);
  };
  return w;
}
function buildInt(field, value, onChange) { return buildNumber(field, value, onChange, true); }

function buildBool(field, value, onChange) {
  var w = mkEl('div', 'fld fld-check');
  setAttr(w, 'data-fld', String(field && field.key != null ? field.key : ''));
  setAttr(w, 'data-kind', 'bool');
  var cb = mkEl('input');
  setAttr(cb, 'type', 'checkbox');
  cb.checked = !!value;
  var lab = mkEl('span', 'fld-label');
  lab.textContent = String((field && (field.label || field.key)) || '');
  if (field && field.danger) {
    var badge = mkEl('span', 'fld-badge');
    badge.textContent = 'RAW';
    lab.appendChild(badge);
  }
  w.appendChild(cb);
  w.appendChild(lab);
  bindCommit(cb, function () { onChange(!!cb.checked); });
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== cb) cb.checked = !!v;
  };
  return w;
}

function buildColor(field, value, onChange) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var el = textField('text', value);
  el.className = 'field ta-hex';
  bindCommit(el, function () {
    var v = el.value.trim();
    if (v === '') { hideNote(note); onChange(null); return; }
    if (!isHexColor(v)) { showNote(note, 'Hex refused: use #abc or #aabbcc — the last good value is kept.'); return; }
    hideNote(note);
    onChange(v);
  });
  w.appendChild(el);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== el) { el.value = str(v); hideNote(note); }
  };
  return w;
}

function buildSlug(field, value, onChange) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var el = textField('text', value);
  bindCommit(el, function () {
    var v = el.value.trim();
    if (v === '') { hideNote(note); onChange(null); return; }
    var prob = slugProblem(v);
    if (prob) { showNote(note, 'Refused: ' + prob); return; }
    hideNote(note);
    onChange(v);
  });
  w.appendChild(el);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== el) { el.value = str(v); hideNote(note); }
  };
  return w;
}

function buildUrl(field, value, onChange) {
  var w = fldWrap(field);
  var el = textField('text', value);
  bindCommit(el, function () {
    var v = el.value.trim();
    onChange(v === '' ? null : v);
  });
  w.appendChild(el);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== el) el.value = str(v);
  };
  return w;
}

function buildAsset(field, value, onChange) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var row = mkEl('div', 'fld-row');
  var el = textField('text', value);
  setAttr(el, 'list', 'asset-options');
  el.placeholder = 'asset name';
  var btn = uploadBtn(note);
  var fi = btn.__fileInput;
  btn.__onAsset = function (name) { el.value = name; onChange(name); };
  bindLive(el, function () { onChange(el.value); });
  row.appendChild(el);
  row.appendChild(btn);
  w.appendChild(row);
  w.appendChild(fi);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== el) { el.value = str(v); hideNote(note); }
  };
  return w;
}

function buildAssetList(field, value, onChange) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var wrap = mkEl('div', 'rows-wrap');
  var maxItems = (field && typeof field.max_items === 'number' && field.max_items > 0) ? field.max_items : 0;

  /* the builder owns a working copy: every emit hands the model a FRESH array
     (updateProp diffs by reference) and keeps this one in step */
  var rows = Array.isArray(value) ? deepCopy(value) : [];
  function current() { return rows; }
  function emit(next) { rows = next; onChange(rows); }

  function redraw() {
    wrap.innerHTML = '';
    var arr = current();
    for (var i = 0; i < arr.length; i++) {
      (function (idx) {
        var rw = mkEl('div', 'row');
        var rl = mkEl('span', 'row-label');
        rl.textContent = 'asset ' + (idx + 1) + ':';
        var inp = textField('text', arr[idx]);
        setAttr(inp, 'list', 'asset-options');
        inp.className = 'row-field';
        rw.appendChild(rl);
        rw.appendChild(inp);
        var rm = rowRemoveBtn();
        rm.addEventListener('click', function () {
          var next = deepCopy(current());
          next.splice(idx, 1);
          emit(next);
          redraw();
        });
        rw.appendChild(rm);
        wrap.appendChild(rw);
        bindLive(inp, function () {
          var next = deepCopy(current());
          next[idx] = inp.value;
          emit(next);
        });
      })(i);
    }
    var bar = mkEl('div', 'fld-row');
    var add = rowsAddBtn('asset');
    if (maxItems && current().length >= maxItems) add.disabled = true;
    add.addEventListener('click', function () {
      var next = deepCopy(current());
      next.push('');
      emit(next);
      redraw();
    });
    var btn = uploadBtn(note);
    btn.__onAsset = function (name) {
      var next = deepCopy(current());
      next.push(name);
      emit(next);
      redraw();
    };
    bar.appendChild(add);
    bar.appendChild(btn);
    wrap.appendChild(bar);
    wrap.appendChild(btn.__fileInput);
  }
  redraw();
  w.appendChild(wrap);
  fldHelp(w, field);
  w.__syncFrom = function () { /* rows rebuild on every emit; nothing to sync */ };
  return w;
}

function buildStrings(field, value, onChange) {
  var w = fldWrap(field);
  var wrap = mkEl('div', 'rows-wrap');
  var maxItems = (field && typeof field.max_items === 'number' && field.max_items > 0) ? field.max_items : 0;

  var rows = Array.isArray(value) ? deepCopy(value) : [];
  function current() { return rows; }
  function emit(next) { rows = next; onChange(rows); }

  function redraw() {
    wrap.innerHTML = '';
    var arr = current();
    for (var i = 0; i < arr.length; i++) {
      (function (idx) {
        var rw = mkEl('div', 'row');
        var rl = mkEl('span', 'row-label');
        rl.textContent = 'line ' + (idx + 1) + ':';
        var inp = textField('text', arr[idx]);
        inp.className = 'row-field';
        rw.appendChild(rl);
        rw.appendChild(inp);
        var rm = rowRemoveBtn();
        rm.addEventListener('click', function () {
          var next = deepCopy(current());
          next.splice(idx, 1);
          emit(next);
          redraw();
        });
        rw.appendChild(rm);
        wrap.appendChild(rw);
        bindLive(inp, function () {
          var next = deepCopy(current());
          next[idx] = inp.value;
          emit(next);
        });
      })(i);
    }
    var add = rowsAddBtn('line');
    if (maxItems && current().length >= maxItems) add.disabled = true;
    add.addEventListener('click', function () {
      var next = deepCopy(current());
      next.push('');
      emit(next);
      redraw();
    });
    wrap.appendChild(add);
  }
  redraw();
  w.appendChild(wrap);
  fldHelp(w, field);
  w.__syncFrom = function () { /* rows rebuild on every emit */ };
  return w;
}

function subDefault(sf) {
  return (sf && sf.default !== undefined && sf.default !== null) ? deepCopy(sf.default) : '';
}

function buildObjects(field, value, onChange) {
  var w = fldWrap(field);
  var wrap = mkEl('div', 'rows-wrap');
  var subs = (field && Array.isArray(field.fields)) ? field.fields : [];
  var maxItems = (field && typeof field.max_items === 'number' && field.max_items > 0) ? field.max_items : 0;

  var rows = Array.isArray(value) ? deepCopy(value) : [];
  function current() { return rows; }
  function emit(next) { rows = next; onChange(rows); }

  function redraw() {
    wrap.innerHTML = '';
    var arr = current();
    for (var i = 0; i < arr.length; i++) {
      (function (idx) {
        var rw = mkEl('div', 'row');
        var row = (arr[idx] && typeof arr[idx] === 'object') ? arr[idx] : {};
        for (var si = 0; si < subs.length; si++) {
          (function (sf) {
            var sub = buildControl(sf, (row[sf.key] !== undefined && row[sf.key] !== null) ? row[sf.key] : sf.default,
              function (v) {
                var next = deepCopy(current());
                if (!next[idx] || typeof next[idx] !== 'object') next[idx] = {};
                next[idx][sf.key] = v;
                emit(next);
              });
            sub.classList.add('fld-sub');
            rw.appendChild(sub);
          })(subs[si]);
        }
        var rm = rowRemoveBtn();
        rm.addEventListener('click', function () {
          var next = deepCopy(current());
          next.splice(idx, 1);
          emit(next);
          redraw();
        });
        rw.appendChild(rm);
        wrap.appendChild(rw);
      })(i);
    }
    var add = rowsAddBtn('row');
    if (maxItems && current().length >= maxItems) add.disabled = true;
    add.addEventListener('click', function () {
      var next = deepCopy(current());
      var fresh = {};
      for (var si2 = 0; si2 < subs.length; si2++) fresh[subs[si2].key] = subDefault(subs[si2]);
      next.push(fresh);
      emit(next);
      redraw();
    });
    wrap.appendChild(add);
  }
  redraw();
  w.appendChild(wrap);
  fldHelp(w, field);
  w.__syncFrom = function () { /* rows rebuild on every emit */ };
  return w;
}

/* The link kind is virtual: it edits props.to / props.url / props.newtab /
   props.anchor as one control. Mode page writes "to" (a page key from the
   datalist) plus an optional anchor; mode url writes "url" + newtab; mode
   none removes all three. The host's onChange accepts (key, value) and the
   REMOVE sentinel for the deletes. */
function buildLink(field, value, onChange) {
  var v = (value && typeof value === 'object') ? value : { to: '', url: '', newtab: false, anchor: '' };
  var w = fldWrap(field);
  var note = fldNote(w);

  var modeSel = makeSelect('', [['page', 'to a page'], ['url', 'to a URL'], ['none', 'no link']]);
  var toRow = mkEl('div', 'fld-row');
  var toIn = textField('text', v.to);
  setAttr(toIn, 'list', 'page-options');
  toIn.placeholder = 'page key';
  toRow.appendChild(toIn);
  var anRow = mkEl('div', 'fld-row');
  var anIn = textField('text', v.anchor);
  anIn.placeholder = 'anchor (optional)';
  anRow.appendChild(anIn);
  var urlRow = mkEl('div', 'fld-row');
  var urlIn = textField('text', v.url);
  urlIn.placeholder = 'https://…';
  urlRow.appendChild(urlIn);
  var ntRow = mkEl('div', 'fld-check');
  var nt = mkEl('input');
  setAttr(nt, 'type', 'checkbox');
  nt.checked = !!v.newtab;
  var ntLab = mkEl('span', 'fld-label');
  ntLab.textContent = 'open in a new tab';
  ntRow.appendChild(nt);
  ntRow.appendChild(ntLab);

  var mode = (v.url != null && String(v.url) !== '') ? 'url'
           : (v.to != null && String(v.to) !== '') ? 'page' : 'none';
  function applyMode(m) {
    toRow.style.display = (m === 'page') ? '' : 'none';
    anRow.style.display = (m === 'page') ? '' : 'none';
    urlRow.style.display = (m === 'url') ? '' : 'none';
    ntRow.style.display = (m === 'url') ? '' : 'none';
  }
  function setMode(m) {
    mode = m;
    modeSel.selectedIndex = (m === 'url') ? 1 : (m === 'none' ? 2 : 0);
    applyMode(m);
  }
  setMode(mode);

  bindCommit(modeSel, function () {
    var m = val(modeSel);
    setMode(m);
    if (m === 'page') { onChange('url', REMOVE); onChange('newtab', REMOVE); }
    else if (m === 'url') { onChange('to', REMOVE); }
    else { onChange('to', REMOVE); onChange('url', REMOVE); onChange('newtab', REMOVE); }
  });
  bindLive(toIn, function () {
    var key = toIn.value.trim();
    if (key === '') { onChange('to', REMOVE); return; }
    if (pageKeys().indexOf(key) >= 0) onChange('to', key);
  });
  bindCommit(anIn, function () {
    var av = anIn.value.trim();
    if (av === '') { onChange('anchor', REMOVE); return; }
    var prob = slugProblem(av);
    if (prob) { showNote(note, 'Anchor refused: ' + prob); return; }
    hideNote(note);
    onChange('anchor', av);
  });
  bindLive(urlIn, function () {
    var u = urlIn.value.trim();
    if (u !== '') onChange('url', u);
  });
  bindCommit(nt, function () {
    var u = urlIn.value.trim();
    if (u !== '') {
      onChange('url', u);
      onChange('newtab', !!nt.checked);
    }
  });

  w.appendChild(modeSel);
  w.appendChild(toRow);
  w.appendChild(anRow);
  w.appendChild(urlRow);
  w.appendChild(ntRow);
  fldHelp(w, field);
  w.__syncFrom = function (nv) {
    var o = (nv && typeof nv === 'object') ? nv : { to: '', url: '', newtab: false, anchor: '' };
    if (document.activeElement !== toIn) toIn.value = str(o.to);
    if (document.activeElement !== anIn) anIn.value = str(o.anchor);
    if (document.activeElement !== urlIn) urlIn.value = str(o.url);
    if (document.activeElement !== nt) nt.checked = !!o.newtab;
  };
  return w;
}

function buildRaw(field, value, onChange) {
  var w = fldWrap(field);           // fldWrap adds the red RAW badge when field.danger
  var ta = areaField(value, 6);
  setAttr(ta, 'spellcheck', 'false');
  bindLive(ta, function () { onChange(ta.value); });
  w.appendChild(ta);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== ta) ta.value = str(v);
  };
  return w;
}

function buildJson(field, value, onChange) {
  var w = fldWrap(field);
  var note = fldNote(w);
  var ta = areaField(value == null ? '' : (typeof value === 'string' ? value : JSON.stringify(value, null, 2)), 5);
  setAttr(ta, 'spellcheck', 'false');
  bindCommit(ta, function () {
    try {
      var parsed = JSON.parse(ta.value);
      hideNote(note);
      onChange(parsed);
    } catch (e) {
      showNote(note, 'JSON refused: ' + String(e) + ' — the last good value is kept.');
    }
  });
  w.appendChild(ta);
  fldHelp(w, field);
  w.__syncFrom = function (v) {
    if (document.activeElement !== ta) {
      ta.value = (v == null) ? '' : (typeof v === 'string' ? v : JSON.stringify(v, null, 2));
      hideNote(note);
    }
  };
  return w;
}

export var BUILDERS = {
  text: buildText,
  richtext: buildRichtext,
  textarea: buildTextarea,
  enum: buildEnum,
  int: buildInt,
  number: buildNumber,
  bool: buildBool,
  color: buildColor,
  slug: buildSlug,
  url: buildUrl,
  asset: buildAsset,
  asset_list: buildAssetList,
  strings: buildStrings,
  objects: buildObjects,
  link: buildLink,
  raw_html: buildRaw,
  raw_css: buildRaw,
  json: buildJson
};

/* Build one control for a schema field. onChange(value) writes the field's
   prop; onChange(key, value) writes a named prop (the link kind); a value of
   REMOVE deletes the prop. The returned element carries __syncFrom(value) so
   the host can refresh it after a canvas-side edit without stealing focus. */
export function buildControl(field, value, onChange) {
  var kind = (field && typeof field.kind === 'string') ? field.kind : 'text';
  var b = BUILDERS[kind];
  if (!b) b = BUILDERS.text;
  return b(field, value, onChange);
}