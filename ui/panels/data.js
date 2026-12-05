import { mkEl, setAttr, val, setStatus, slugProblem, DATA_BODY } from '../js/dom.js';
import { S } from '../js/state.js';
import { schemaCollections, schemaFieldKinds } from '../js/schema.js';
import { openConfirm } from '../js/pages.js';
import { buildControl } from './controls/index.js';
import * as controller from '../canvas/controller.js';

/* ---------- collections + items editor (the Data rail tab) ---------- */

/* Reads the lenient collections model straight off S.model -- the schema's
   collections summary is optional and never required (the noschema pattern):
   with no schema, no collections key, or no items key the panel still
   renders and every mutation works. model.collections is an array of
   {key, label, singular, slug_field, date_field, draft_field, fields:[{key,
   kind, required}]}; model.items is {"<key>": [{id, fields:{...}}]}; a page
   bound to a collection carries "collection": "<key>" and "template": true.
   ALL mutations go through controller.commit (labels collection:add/edit/
   delete, item:add/edit/delete, page:bind) so undo covers them; commit
   schedules the save itself. */

var openCkey = null;      // the collection whose items are shown
var openIid = null;       // the item being edited (null = the item list)
var formOpen = false;     // the new/edit collection form is on screen
var editKey = null;       // the collection key being edited (null = new)
var draft = null;         // working copy of the collection form {key, label, ..., fields:[]}
var draftRev = 0;         // bumped when the draft's field ROWS change (add/remove)
var lastSig = null;       // the full signature (structure + values) last rendered

/* Kinds the new-collection form offers. The item editor maps each onto the
   schema-driven control builders; "date" has no builder of its own and
   degrades to the text builder (dates are plain strings in the model). */
var COLLECTION_FIELD_KINDS = ['text', 'richtext', 'textarea', 'url', 'asset', 'bool', 'date'];

/* The page-binding select's "not bound" option value. A non-empty sentinel
   so dom.js val() never falls back to the option's textContent. */
var UNBOUND = '__none__';

/* The field kinds offered in the collection form, as [key, label] pairs. The
   schema's summary.field_kinds wins when present (it is what the server's
   collections engine actually accepts); the built-in list is the fallback so
   the form works with no schema (the noschema pattern). Built-in kinds the
   schema omits are still appended, so a kind is never lost. */
function fieldKindOptions() {
  var sk = schemaFieldKinds();
  var out = [];
  var seen = {};
  if (sk) {
    for (var i = 0; i < sk.length; i++) {
      if (sk[i] && sk[i][0] && !seen[sk[i][0]]) { seen[sk[i][0]] = true; out.push([sk[i][0], sk[i][1]]); }
    }
  }
  for (var b = 0; b < COLLECTION_FIELD_KINDS.length; b++) {
    if (!seen[COLLECTION_FIELD_KINDS[b]]) { seen[COLLECTION_FIELD_KINDS[b]] = true; out.push([COLLECTION_FIELD_KINDS[b], COLLECTION_FIELD_KINDS[b]]); }
  }
  return out;
}

/* ---------- lenient model access ---------- */

function collectionsList() {
  return (S.model && Array.isArray(S.model.collections)) ? S.model.collections : [];
}
function itemsOf(ckey) {
  if (!S.model || !S.model.items || typeof S.model.items !== 'object') return [];
  var arr = S.model.items[ckey];
  return Array.isArray(arr) ? arr : [];
}
function findCollection(ckey) {
  var list = collectionsList();
  for (var i = 0; i < list.length; i++) {
    if (list[i] && list[i].key === ckey) return list[i];
  }
  return null;
}
function itemCount(ckey) { return itemsOf(ckey).length; }
function fieldKind(f) {
  return (f && typeof f.kind === 'string' && f.kind) ? f.kind : 'text';
}

/* Full signature: structure AND item values. The history hook calls
   renderDataPanel() after every commit (including the per-keystroke item
   edits), and a rebuild would blow away the input under the cursor -- so a
   changed signature only rebuilds when focus is NOT inside the panel;
   otherwise it is deferred to the panel's focusout. */
function fullSig() {
  var parts = [];
  var list = collectionsList();
  for (var i = 0; i < list.length; i++) {
    var c = list[i];
    if (!c) continue;
    parts.push(String(c.key) + ':' + itemCount(c.key));
    var fs = Array.isArray(c.fields) ? c.fields : [];
    for (var f = 0; f < fs.length; f++) {
      if (fs[f]) parts.push('fld=' + String(fs[f].key) + ':' + fieldKind(fs[f]) + ':' + (fs[f].required ? 1 : 0));
    }
    var items = itemsOf(c.key);
    for (var j = 0; j < items.length; j++) {
      var it = items[j];
      if (!it) continue;
      parts.push('it=' + String(it.id));
      var fields = (it.fields && typeof it.fields === 'object') ? it.fields : {};
      for (var k in fields) {
        if (Object.prototype.hasOwnProperty.call(fields, k)) parts.push(String(k) + '=' + String(fields[k]));
      }
    }
  }
  if (openCkey) parts.push('open=' + openCkey);
  if (openIid) parts.push('item=' + openIid);
  if (formOpen) parts.push('form=' + (editKey || 'new') + ':' + draftRev);
  if (S.model && Array.isArray(S.model.pages)) {
    for (var p = 0; p < S.model.pages.length; p++) {
      var pg = S.model.pages[p];
      if (!pg) continue;
      parts.push('pg=' + String(pg.key) + ':' + String(pg.title));
      if (pg.collection) parts.push('bind=' + String(pg.key) + '->' + String(pg.collection));
    }
  }
  return parts.join('|');
}

/* True only when the cursor sits in a text-like control inside the panel:
   that is the one case where rebuilding would destroy what the user is
   typing into. Buttons and selects inside the panel rebuild immediately. */
function focusInPanel() {
  try {
    var a = document.activeElement;
    if (!a || !DATA_BODY || !DATA_BODY.contains || !DATA_BODY.contains(a)) return false;
    var tag = String(a.tagName || '').toUpperCase();
    if (tag === 'TEXTAREA' || a.isContentEditable) return true;
    if (tag === 'SELECT') return false;
    if (tag === 'INPUT') {
      var t = String(a.getAttribute('type') || 'text').toLowerCase();
      return t !== 'checkbox' && t !== 'radio' && t !== 'button' && t !== 'file';
    }
    return false;
  } catch (e) { return false; }
}

/* ---------- public API ---------- */

var pendingRender = false;

/* Called once from boot(): hooks the history stream (undo/redo and every
   commit re-render the panel, deferred while a field has focus) and renders. */
export function initDataPanel() {
  controller.onHistoryChange(function () { renderDataPanel(); });
  if (DATA_BODY && DATA_BODY.addEventListener) {
    DATA_BODY.addEventListener('focusout', function () {
      if (pendingRender) { pendingRender = false; renderNow(); }
    });
  }
  renderDataPanel();
}

export function renderDataPanel() {
  if (!DATA_BODY) return;
  if (!S.model) {
    DATA_BODY.innerHTML = '';
    DATA_BODY.appendChild(mkEl('div', 'data-empty', 'Loading the project…'));
    return;
  }
  var sig = fullSig();
  if (sig === lastSig) return;            // nothing changed: keep the DOM
  if (focusInPanel()) { pendingRender = true; return; }   // typing: defer
  renderNow();
}

function renderNow() {
  lastSig = fullSig();
  DATA_BODY.innerHTML = '';
  renderCollectionsList();
  renderItemsSection();
  renderPageBinding();
}

/* ---------- collections list + new/edit form ---------- */

function renderCollectionsList() {
  var list = collectionsList();

  var head = mkEl('div', 'data-sec-head');
  head.appendChild(mkEl('span')).textContent = 'Collections';
  var addBtn = mkEl('button', 'data-btn data-btn-add');
  addBtn.textContent = formOpen ? 'Close' : '+ New collection';
  addBtn.addEventListener('click', function () {
    if (formOpen) { formOpen = false; editKey = null; draft = null; }
    else { formOpen = true; editKey = null; draft = blankDraft(); }
    renderDataPanel();
  });
  head.appendChild(addBtn);
  DATA_BODY.appendChild(head);

  if (formOpen) DATA_BODY.appendChild(buildCollectionForm());

  if (!list.length && !formOpen) {
    DATA_BODY.appendChild(mkEl('div', 'data-empty',
      'No collections yet. A collection is a set of items (blog posts, products, …) with shared fields; '
      + 'a page bound to it becomes an item template. '
      + (schemaCollections() ? 'The schema lists collections, but this project has none yet.'
                             : 'Create one to get started.')));
    return;
  }
  if (!list.length) return;

  var ul = mkEl('div', 'data-list');
  for (var i = 0; i < list.length; i++) {
    (function (c) {
      var row = mkEl('div', 'data-row' + (c.key === openCkey ? ' data-row-open' : ''));
      var main = mkEl('button', 'data-row-main');
      main.type = 'button';
      main.appendChild(mkEl('span', 'data-row-label', String(c.label || c.key)));
      var meta = mkEl('code', 'data-row-meta');
      meta.textContent = ' ' + String(c.key) + ' · ' + itemCount(c.key) + ' item' + (itemCount(c.key) === 1 ? '' : 's');
      main.appendChild(meta);
      main.addEventListener('click', function () {
        openCkey = (openCkey === c.key) ? null : c.key;
        openIid = null;
        renderDataPanel();
      });
      row.appendChild(main);

      var edit = mkEl('button', 'data-btn');
      edit.textContent = 'Edit';
      edit.addEventListener('click', function () {
        formOpen = true; editKey = c.key; draft = draftFrom(c);
        renderDataPanel();
      });
      row.appendChild(edit);

      var del = mkEl('button', 'data-btn data-btn-danger');
      del.textContent = 'Delete';
      del.addEventListener('click', function () { doDeleteCollection(c.key); });
      row.appendChild(del);

      ul.appendChild(row);
    })(list[i]);
  }
  DATA_BODY.appendChild(ul);
}

function blankDraft() {
  return { key: '', label: '', singular: '', slug_field: '', date_field: '', draft_field: '', fields: [] };
}
function draftFrom(c) {
  var fs = Array.isArray(c.fields) ? c.fields : [];
  var fields = [];
  for (var i = 0; i < fs.length; i++) {
    var f = fs[i] || {};
    fields.push({ key: String(f.key == null ? '' : f.key), kind: fieldKind(f), required: !!f.required });
  }
  return {
    key: String(c.key == null ? '' : c.key),
    label: String(c.label == null ? '' : c.label),
    singular: String(c.singular == null ? '' : c.singular),
    slug_field: String(c.slug_field == null ? '' : c.slug_field),
    date_field: String(c.date_field == null ? '' : c.date_field),
    draft_field: String(c.draft_field == null ? '' : c.draft_field),
    fields: fields
  };
}

function buildCollectionForm() {
  var isNew = (editKey == null);
  var wrap = mkEl('div', 'data-form');

  function textRow(labelTxt, get, set, placeholder, disabled) {
    var d = mkEl('div', 'data-form-row');
    d.appendChild(mkEl('span', 'data-form-k', labelTxt));
    var inp = mkEl('input', 'data-input');
    setAttr(inp, 'type', 'text');
    inp.value = String(get() == null ? '' : get());
    if (placeholder) setAttr(inp, 'placeholder', placeholder);
    if (disabled) inp.disabled = true;
    inp.addEventListener('input', function () { set(inp.value); });
    d.appendChild(inp);
    wrap.appendChild(d);
    return inp;
  }

  textRow('key', function () { return draft.key; }, function (v) { draft.key = v; },
    'slug (unique)', !isNew);
  textRow('label', function () { return draft.label; }, function (v) { draft.label = v; }, 'Blog posts');
  textRow('singular', function () { return draft.singular; }, function (v) { draft.singular = v; }, 'post');
  textRow('slug field', function () { return draft.slug_field; }, function (v) { draft.slug_field = v; }, 'slug');
  textRow('date field', function () { return draft.date_field; }, function (v) { draft.date_field = v; }, 'date');
  textRow('draft field', function () { return draft.draft_field; }, function (v) { draft.draft_field = v; }, 'draft');

  /* field rows: key + kind + required */
  var fh = mkEl('div', 'data-form-fields-head');
  fh.appendChild(mkEl('span', 'data-form-k', 'fields'));
  var addField = mkEl('button', 'data-btn');
  addField.textContent = '+ field';
  addField.addEventListener('click', function () {
    draft.fields.push({ key: '', kind: 'text', required: false });
    draftRev += 1;
    renderDataPanel();
  });
  fh.appendChild(addField);
  wrap.appendChild(fh);

  var rows = mkEl('div', 'data-field-rows');
  for (var i = 0; i < draft.fields.length; i++) {
    (function (idx) {
      var f = draft.fields[idx];
      var rw = mkEl('div', 'data-field-row');
      var ki = mkEl('input', 'data-input');
      setAttr(ki, 'type', 'text');
      ki.value = String(f.key == null ? '' : f.key);
      setAttr(ki, 'placeholder', 'field key');
      ki.addEventListener('input', function () { f.key = ki.value; });
      rw.appendChild(ki);

      var sel = mkEl('select', 'data-input');
      var kinds = fieldKindOptions();
      for (var k = 0; k < kinds.length; k++) {
        var o = mkEl('option');
        setAttr(o, 'value', kinds[k][0]);
        o.textContent = kinds[k][1];
        sel.appendChild(o);
      }
      var cur = fieldKind(f);
      var found = false;
      for (var j = 0; j < sel.options.length; j++) {
        if (sel.options[j].getAttribute('value') === cur) { sel.selectedIndex = j; found = true; }
      }
      if (!found) sel.selectedIndex = 0;
      sel.addEventListener('change', function () { f.kind = val(sel); });
      rw.appendChild(sel);

      var cb = mkEl('input');
      setAttr(cb, 'type', 'checkbox');
      cb.checked = !!f.required;
      cb.addEventListener('change', function () { f.required = !!cb.checked; });
      var cbLab = mkEl('span', 'data-form-req');
      cbLab.textContent = 'required';
      rw.appendChild(cb);
      rw.appendChild(cbLab);

      var rm = mkEl('button', 'data-btn data-btn-danger');
      rm.textContent = '×';
      rm.addEventListener('click', function () {
        draft.fields.splice(idx, 1);
        draftRev += 1;
        renderDataPanel();
      });
      rw.appendChild(rm);

      rows.appendChild(rw);
    })(i);
  }
  wrap.appendChild(rows);

  var btns = mkEl('div', 'data-form-btns');
  var save = mkEl('button', 'data-btn data-btn-primary');
  save.textContent = isNew ? 'Add collection' : 'Save changes';
  var cancel = mkEl('button', 'data-btn');
  cancel.textContent = 'Cancel';
  btns.appendChild(save);
  btns.appendChild(cancel);
  wrap.appendChild(btns);

  save.addEventListener('click', function () {
    if (isNew) doAddCollection();
    else doEditCollection();
  });
  cancel.addEventListener('click', function () {
    formOpen = false; editKey = null; draft = null;
    renderDataPanel();
  });
  return wrap;
}

function validateDraft() {
  var prob = slugProblem(String(draft.key).trim());
  if (prob) return 'key: ' + prob;
  if (editKey == null) {
    var list = collectionsList();
    for (var i = 0; i < list.length; i++) {
      if (list[i] && list[i].key === String(draft.key).trim()) return 'key "' + String(draft.key).trim() + '" already used';
    }
  }
  var seen = {};
  for (var f = 0; f < draft.fields.length; f++) {
    var fk = String(draft.fields[f].key).trim();
    if (!fk) return 'every field needs a key';
    var fprob = slugProblem(fk);
    if (fprob) return 'field key "' + fk + '": ' + fprob;
    if (seen[fk]) return 'duplicate field key "' + fk + '"';
    seen[fk] = true;
  }
  return null;
}

function doAddCollection() {
  var prob = validateDraft();
  if (prob) { setStatus('Collection refused', prob); return; }
  var key = String(draft.key).trim();
  var c = {
    key: key,
    label: String(draft.label).trim() || key,
    singular: String(draft.singular).trim() || key,
    slug_field: String(draft.slug_field).trim(),
    date_field: String(draft.date_field).trim(),
    draft_field: String(draft.draft_field).trim(),
    fields: draft.fields.map(function (f) {
      return { key: String(f.key).trim(), kind: fieldKind(f), required: !!f.required };
    })
  };
  formOpen = false; editKey = null; draft = null;
  openCkey = key;
  openIid = null;
  var made = controller.commit('collection:add', function () {
    if (!Array.isArray(S.model.collections)) S.model.collections = [];
    S.model.collections.push(c);
    if (!S.model.items || typeof S.model.items !== 'object') S.model.items = {};
    if (!Array.isArray(S.model.items[key])) S.model.items[key] = [];
  });
  if (!made) { formOpen = true; editKey = null; return; }
  setStatus('Collection added', '"' + c.key + '" is ready — add items to it');
}

function doEditCollection() {
  var prob = validateDraft();
  if (prob) { setStatus('Collection refused', prob); return; }
  var key = String(editKey);
  var c = findCollection(key);
  if (!c) { setStatus('Collection edit refused', 'that collection no longer exists'); formOpen = false; editKey = null; draft = null; renderDataPanel(); return; }
  var label = String(draft.label).trim();
  var singular = String(draft.singular).trim();
  var slugField = String(draft.slug_field).trim();
  var dateField = String(draft.date_field).trim();
  var draftField = String(draft.draft_field).trim();
  var fields = draft.fields.map(function (f) {
    return { key: String(f.key).trim(), kind: fieldKind(f), required: !!f.required };
  });
  formOpen = false; editKey = null; draft = null;
  controller.commit('collection:edit', function () {
    var c2 = findCollection(key);
    if (!c2) return;
    c2.label = label;
    c2.singular = singular;
    c2.slug_field = slugField;
    c2.date_field = dateField;
    c2.draft_field = draftField;
    c2.fields = fields;
  });
  setStatus('Collection saved', '"' + key + '" updated');
}

function doDeleteCollection(ckey) {
  var c = findCollection(ckey);
  if (!c) return;
  var n = itemCount(ckey);
  openConfirm(DATA_BODY,
    'Delete collection "' + String(ckey) + '" and its ' + n + ' item' + (n === 1 ? '' : 's')
    + '? Pages bound to it keep their content but lose the binding. This cannot be undone.',
    function () {
      if (openCkey === ckey) { openCkey = null; openIid = null; }
      controller.commit('collection:delete', function () {
        var list = collectionsList();
        for (var i = 0; i < list.length; i++) {
          if (list[i] && list[i].key === ckey) { list.splice(i, 1); break; }
        }
        if (S.model.items && typeof S.model.items === 'object') delete S.model.items[ckey];
        var pages = Array.isArray(S.model.pages) ? S.model.pages : [];
        for (var p = 0; p < pages.length; p++) {
          if (pages[p] && pages[p].collection === ckey) {
            delete pages[p].collection;
            delete pages[p].template;
          }
        }
      }, { patch: 'main' });
      setStatus('Collection deleted', '"' + String(ckey) + '" and its items are gone');
    });
}

/* ---------- item list + item editor ---------- */

/* The title-ish value shown in the item list: the slug field if the
   collection names one, else the first field, else the id. */
function itemTitle(c, item) {
  var fields = (item && item.fields && typeof item.fields === 'object') ? item.fields : {};
  var fs = Array.isArray(c.fields) ? c.fields : [];
  var fkey = null;
  if (c.slug_field && fields[c.slug_field] != null && String(fields[c.slug_field]) !== '') fkey = c.slug_field;
  else if (fs.length && fs[0] && fs[0].key && fields[fs[0].key] != null && String(fields[fs[0].key]) !== '') fkey = fs[0].key;
  if (fkey) return String(fields[fkey]);
  return String(item && item.id != null ? item.id : '(item)');
}
function itemDate(c, item) {
  if (!c || !c.date_field) return '';
  var fields = (item && item.fields && typeof item.fields === 'object') ? item.fields : {};
  var v = fields[c.date_field];
  return (v == null) ? '' : String(v);
}

function renderItemsSection() {
  if (!openCkey) return;
  var c = findCollection(openCkey);
  if (!c) { openCkey = null; openIid = null; return; }

  var sec = mkEl('div', 'data-sec');
  var head = mkEl('div', 'data-sec-head');
  head.appendChild(mkEl('span')).textContent = String(c.label || c.key) + ' — items';
  var addItem = mkEl('button', 'data-btn data-btn-add');
  addItem.textContent = '+ New item';
  addItem.addEventListener('click', function () { doAddItem(c); });
  head.appendChild(addItem);
  sec.appendChild(head);

  var items = itemsOf(c.key);
  if (!items.length) {
    sec.appendChild(mkEl('div', 'data-empty', 'No items yet — "+ New item" creates one with the required fields filled in.'));
  } else {
    var ul = mkEl('div', 'data-list');
    for (var i = 0; i < items.length; i++) {
      (function (item, idx) {
        var row = mkEl('div', 'data-row' + (item.id === openIid ? ' data-row-open' : ''));
        var main = mkEl('button', 'data-row-main');
        main.type = 'button';
        main.appendChild(mkEl('span', 'data-row-label', itemTitle(c, item)));
        var d = itemDate(c, item);
        if (d) {
          var dc = mkEl('code', 'data-row-meta');
          dc.textContent = ' ' + d;
          main.appendChild(dc);
        }
        main.addEventListener('click', function () {
          openIid = (openIid === item.id) ? null : item.id;
          renderDataPanel();
        });
        row.appendChild(main);

        var edit = mkEl('button', 'data-btn');
        edit.textContent = 'Edit';
        edit.addEventListener('click', function () {
          openIid = item.id;
          renderDataPanel();
        });
        row.appendChild(edit);

        var del = mkEl('button', 'data-btn data-btn-danger');
        del.textContent = 'Delete';
        del.addEventListener('click', function () { doDeleteItem(c, item); });
        row.appendChild(del);

        ul.appendChild(row);
      })(items[i], i);
    }
    sec.appendChild(ul);
  }

  if (openIid != null) {
    var item = null;
    for (var k = 0; k < items.length; k++) {
      if (items[k] && items[k].id === openIid) { item = items[k]; break; }
    }
    if (!item) { openIid = null; }
    else sec.appendChild(buildItemForm(c, item));
  }

  DATA_BODY.appendChild(sec);
}

/* The item form is generated from collection.fields with the same
   schema-driven control builders the inspector uses; each onChange writes
   items[ckey][i].fields[key] through a coalescing commit, so typing is one
   undo step per field and the panel never re-renders under the cursor. */
function buildItemForm(c, item) {
  var wrap = mkEl('div', 'data-item-form');
  var head = mkEl('div', 'data-sec-head');
  head.appendChild(mkEl('span')).textContent = 'Editing ' + itemTitle(c, item);
  var close = mkEl('button', 'data-btn');
  close.textContent = 'Close';
  close.addEventListener('click', function () { openIid = null; renderDataPanel(); });
  head.appendChild(close);
  wrap.appendChild(head);

  var fs = Array.isArray(c.fields) ? c.fields : [];
  if (!fs.length) {
    wrap.appendChild(mkEl('div', 'data-empty', 'This collection has no fields — add some from the collection form.'));
    return wrap;
  }
  var fields = (item.fields && typeof item.fields === 'object') ? item.fields : {};
  for (var i = 0; i < fs.length; i++) {
    (function (f) {
      if (!f || !f.key) return;
      var kind = fieldKind(f);
      var spec = { key: f.key, kind: (kind === 'date') ? 'text' : kind, label: String(f.key), required: !!f.required };
      var value = (fields[f.key] !== undefined && fields[f.key] !== null) ? fields[f.key]
                : ((f.default !== undefined && f.default !== null) ? f.default : '');
      var ctl = buildControl(spec, value, function (v) {
        controller.commit('item:edit:' + String(c.key) + ':' + String(item.id) + ':' + String(f.key), function () {
          var arr = itemsOf(c.key);
          var it = null;
          for (var j = 0; j < arr.length; j++) {
            if (arr[j] && arr[j].id === item.id) { it = arr[j]; break; }
          }
          if (!it) return;
          if (!it.fields || typeof it.fields !== 'object') it.fields = {};
          it.fields[f.key] = v;
        });
      });
      wrap.appendChild(ctl);
    })(fs[i]);
  }
  return wrap;
}

function newItemId() {
  return 'i_' + Math.random().toString(16).slice(2, 8);
}

function doAddItem(c) {
  var id = newItemId();
  var fields = {};
  var fs = Array.isArray(c.fields) ? c.fields : [];
  for (var i = 0; i < fs.length; i++) {
    var f = fs[i];
    if (!f || !f.key) continue;
    if (!f.required) continue;             // optional fields stay absent until filled
    var kind = fieldKind(f);
    if (kind === 'bool') fields[f.key] = false;
    else if (kind === 'date') fields[f.key] = new Date().toISOString().slice(0, 10);
    else fields[f.key] = '';
  }
  openIid = id;
  var made = controller.commit('item:add', function () {
    if (!S.model.items || typeof S.model.items !== 'object') S.model.items = {};
    if (!Array.isArray(S.model.items[c.key])) S.model.items[c.key] = [];
    S.model.items[c.key].push({ id: id, fields: fields });
  });
  if (!made) { openIid = null; return; }
  setStatus('Item added', 'new ' + String(c.singular || c.key) + ' opened for editing');
}

function doDeleteItem(c, item) {
  openConfirm(DATA_BODY,
    'Delete this ' + String(c.singular || 'item') + ' (“' + itemTitle(c, item) + '”)? This cannot be undone.',
    function () {
      if (openIid === item.id) openIid = null;
      controller.commit('item:delete', function () {
        var arr = itemsOf(c.key);
        for (var i = 0; i < arr.length; i++) {
          if (arr[i] && arr[i].id === item.id) { arr.splice(i, 1); break; }
        }
      });
      setStatus('Item deleted', 'the ' + String(c.singular || 'item') + ' is gone');
    });
}

/* ---------- page binding ---------- */

/* One select per page: binding a page makes it the collection's item
   template (page.collection + page.template); the empty option clears both.
   The canvas re-renders because a template page renders differently. */
function renderPageBinding() {
  var pages = (S.model && Array.isArray(S.model.pages)) ? S.model.pages : [];
  var list = collectionsList();
  if (!pages.length) return;

  var sec = mkEl('div', 'data-sec');
  var head = mkEl('div', 'data-sec-head');
  head.appendChild(mkEl('span')).textContent = 'Collection item templates';
  sec.appendChild(head);
  sec.appendChild(mkEl('div', 'data-help',
    'A page bound to a collection renders its items through the collection’s templates.'));

  for (var i = 0; i < pages.length; i++) {
    (function (pg) {
      if (!pg || !pg.key) return;
      var row = mkEl('div', 'data-bind-row');
      var lab = mkEl('span', 'data-bind-label');
      lab.textContent = String(pg.title || pg.key);
      row.appendChild(lab);

      var sel = mkEl('select', 'data-input');
      /* a non-empty sentinel for "not bound": dom.js val() falls back to
         textContent when an option's value is "", which would hand bindPage
         the label instead of an empty string */
      var oNone = mkEl('option');
      setAttr(oNone, 'value', UNBOUND);
      oNone.textContent = '— not bound —';
      sel.appendChild(oNone);
      for (var k = 0; k < list.length; k++) {
        var o = mkEl('option');
        setAttr(o, 'value', String(list[k].key));
        o.textContent = String(list[k].label || list[k].key);
        sel.appendChild(o);
      }
      var cur = (pg.collection != null) ? String(pg.collection) : UNBOUND;
      var found = false;
      for (var j = 0; j < sel.options.length; j++) {
        if (sel.options[j].getAttribute('value') === cur) { sel.selectedIndex = j; found = true; }
      }
      if (!found) sel.selectedIndex = 0;
      sel.addEventListener('change', function () {
        var v = val(sel);
        bindPage(pg.key, (v === UNBOUND || v === '') ? '' : v);
      });
      row.appendChild(sel);

      sec.appendChild(row);
    })(pages[i]);
  }
  DATA_BODY.appendChild(sec);
}

function bindPage(pageKey, ckey) {
  controller.commit('page:bind', function () {
    var pages = Array.isArray(S.model.pages) ? S.model.pages : [];
    for (var i = 0; i < pages.length; i++) {
      if (pages[i] && pages[i].key === pageKey) {
        if (ckey) { pages[i].collection = ckey; pages[i].template = true; }
        else { delete pages[i].collection; delete pages[i].template; }
        break;
      }
    }
  }, { patch: 'main' });
  if (ckey) setStatus('Page bound', '"' + String(pageKey) + '" is now a ' + String(ckey) + ' item template');
  else setStatus('Page unbound', '"' + String(pageKey) + '" is a plain page again');
}