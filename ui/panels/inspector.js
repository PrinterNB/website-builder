import { mkEl, setAttr, val, setStatus, CARD_AREA } from '../js/dom.js';
import { S } from '../js/state.js';
import { typeLabel, blockIcon } from '../js/icons.js';
import { fieldsFor, isContainerType, childTypesFor, maxChildrenFor } from '../js/schema.js';
import * as controller from '../canvas/controller.js';
import { buildControl, REMOVE } from './controls/index.js';

/* ---------- the schema-driven inspector for the selected block ---------- */

/* Lives under the layers list in the Layers tab (#b-structure). It rebuilds
   when the selection moves (controller.onSelectionChange) and only refreshes
   values in place otherwise, so typing in a field is never interrupted and a
   canvas-side edit still lands in the panel. */

var root = null;          // div.insp-root, appended once into #b-structure
var built = false;
var lastId;               // the selection this root currently reflects
var mobileOn = {};        // "blockId:fieldKey" -> true: write style.mobile, not props
var groupOpen = {};       // "type/group" -> false collapses; default open
var syncers = [];         // per-field {wrap, field} value refreshers

export function initInspector() {
  if (built || !CARD_AREA) return;
  root = mkEl('div', 'insp-root');
  CARD_AREA.appendChild(root);
  built = true;
  lastId = undefined;
  controller.onSelectionChange(function () {
    renderInspector(true);
    /* the inspector lives in the Layers tab; never yank the rail there, a
       status line is enough to tell the user where the fields appeared */
    var node = selectedNode();
    if (node) setStatus('Inspector', typeLabel(node.type) + ' selected — its fields are under the layers list (Layers tab)');
  });
  renderInspector(true);
}

function selectedNode() {
  if (S.selectedId == null) return null;
  var found = controller.findBlock(S.selectedId);
  return found && found.block ? found.block : null;
}

/* ---------- values ---------- */

function linkView(props) {
  return {
    to: (props && typeof props.to === 'string') ? props.to : '',
    url: (props && typeof props.url === 'string') ? props.url : '',
    newtab: !!(props && props.newtab),
    anchor: (props && typeof props.anchor === 'string') ? props.anchor : ''
  };
}
function isEmpty(v) {
  return v == null || v === '' || (Array.isArray(v) && v.length === 0);
}
/* the "required but empty" test: the link kind's value is an object, so it
   needs its own emptiness rule (no target at all) */
function isEmptyValue(node, field) {
  if (field.kind === 'link') {
    var lv = linkView(node.props || {});
    return lv.to === '' && lv.url === '';
  }
  return isEmpty(valueFor(node, field));
}
/* display value: the prop, falling back to the schema default */
function displayValue(node, field) {
  if (field.kind === 'link') return linkView(node.props || {});
  var v = (node.props || {})[field.key];
  if (v === undefined || v === null) v = field.default;
  return v;
}
function mobileOverride(node, field) {
  var style = node.style;
  if (!style || typeof style !== 'object' || !style.mobile || typeof style.mobile !== 'object') return null;
  var v = style.mobile[field.key];
  return (v === undefined) ? null : v;
}
function valueFor(node, field) {
  if (field.responsive && mobileOn[node.id + ':' + field.key]) return mobileOverride(node, field);
  return displayValue(node, field);
}
/* show_if: every condition prop must equal the expected value */
function showIfOk(node, field) {
  var conds = field.show_if;
  if (!Array.isArray(conds) || !conds.length) return true;
  var props = node.props || {};
  for (var i = 0; i < conds.length; i++) {
    var c = conds[i];
    if (!c || !c.length) continue;
    if (props[c[0]] !== c[1]) return false;
  }
  return true;
}

/* ---------- writes (always through the controller) ---------- */

function makeOnChange(node, field) {
  return function (keyOrValue, maybeValue) {
    var key, v;
    if (arguments.length >= 2) { key = String(keyOrValue); v = maybeValue; }
    else { key = field.key; v = keyOrValue; }
    if (v === REMOVE) controller.removeProp(node.id, key);
    else controller.updateProp(node.id, key, v);
  };
}
function makeResponsiveOnChange(node, field, mobileKey) {
  return function (keyOrValue, maybeValue) {
    var key, v;
    if (arguments.length >= 2) { key = String(keyOrValue); v = maybeValue; }
    else { key = field.key; v = keyOrValue; }
    if (mobileOn[mobileKey]) {
      controller.updateStyleMobile(node.id, key, (v === REMOVE) ? null : v);
      return;
    }
    if (v === REMOVE) controller.removeProp(node.id, key);
    else controller.updateProp(node.id, key, v);
  };
}

/* ---------- rendering ---------- */

export function renderInspector(force) {
  if (!built) return;
  var id = S.selectedId;
  if (!force && id === lastId) { syncValues(); return; }
  lastId = id;
  syncers = [];
  root.innerHTML = '';
  var node = selectedNode();
  if (!node) {
    root.appendChild(mkEl('div', 'insp-empty',
      'Select a block — on the canvas or in the layers list — to edit it here.'));
    return;
  }

  var head = mkEl('div', 'insp-head');
  head.appendChild(blockIcon(node.type));
  head.appendChild(mkEl('strong', 'insp-type', typeLabel(node.type)));
  head.appendChild(mkEl('code', 'insp-id', String(node.id == null ? '?' : node.id)));
  root.appendChild(head);

  if (isContainerType(node.type)) renderAddChild(root, node);
  renderGroups(root, node);
}

/* called from renderCards(): full rebuild when the selection moved, an
   in-place value refresh otherwise (canvas inline edits, prop writes) */
export function syncInspectorView() {
  if (!built) return;
  if (S.selectedId !== lastId) { renderInspector(true); return; }
  syncValues();
}

function syncValues() {
  var node = selectedNode();
  if (!node) return;
  for (var i = 0; i < syncers.length; i++) {
    var s = syncers[i];
    try {
      var v = valueFor(node, s.field);
      if (s.wrap.__syncFrom && !s.wrap.contains(document.activeElement)) s.wrap.__syncFrom(v);
      if (s.field.required) {
        if (isEmptyValue(node, s.field)) s.wrap.classList.add('req-missing');
        else s.wrap.classList.remove('req-missing');
      }
    } catch (e) { /* one stale field must not break the rest */ }
  }
}

function renderGroups(host, node) {
  var fs = fieldsFor(node.type);
  var order = [];
  var byName = {};
  for (var i = 0; i < fs.length; i++) {
    var f = fs[i];
    if (!f || !f.key) continue;
    if (!showIfOk(node, f)) continue;
    var g = String(f.group || 'Content');
    if (!byName[g]) {
      byName[g] = { group: g, fields: [], allAdvanced: true };
      order.push(g);
    }
    byName[g].fields.push(f);
    if (!f.advanced) byName[g].allAdvanced = false;
  }
  if (!order.length) {
    host.appendChild(mkEl('div', 'insp-empty', 'No fields for this block type.'));
    return;
  }
  for (var n = 0; n < order.length; n++) {
    var grp = byName[order[n]];
    var sec = mkEl('section', 'insp-group');
    var gkey = String(node.type) + '/' + grp.group;
    var open = (groupOpen[gkey] === undefined) ? !grp.allAdvanced : groupOpen[gkey] !== false;
    setAttr(sec, 'data-open', open ? '1' : '0');
    var headBtn = mkEl('button', 'insp-group-head');
    headBtn.type = 'button';
    headBtn.textContent = grp.group;
    headBtn.addEventListener('click', function (gk, s) {
      return function () {
        var nowOpen = (s.getAttribute('data-open') || '1') !== '1';
        groupOpen[gk] = nowOpen;
        setAttr(s, 'data-open', nowOpen ? '1' : '0');
      };
    }(gkey, sec));
    var body = mkEl('div', 'insp-group-body');
    for (var fi = 0; fi < grp.fields.length; fi++) {
      renderField(body, node, grp.fields[fi]);
    }
    sec.appendChild(headBtn);
    sec.appendChild(body);
    host.appendChild(sec);
  }
}

function renderField(body, node, field) {
  var mobileKey = String(node.id) + ':' + String(field.key);
  var wrap;
  if (field.responsive) {
    var holder = mkEl('div', 'insp-resp');
    var bar = mkEl('div', 'insp-resp-bar');
    var tog = mkEl('button', 'phone-tog');
    tog.type = 'button';
    tog.textContent = 'phone';
    tog.title = 'Toggle between the block prop and its phone override (style.mobile)';
    if (mobileOn[mobileKey]) setAttr(tog, 'data-active', '1');
    bar.appendChild(tog);
    bar.appendChild(mkEl('span', 'insp-resp-hint',
      mobileOn[mobileKey] ? 'writing the phone override' : 'writing the block prop'));
    tog.addEventListener('click', function () {
      mobileOn[mobileKey] = !mobileOn[mobileKey];
      renderInspector(true);
    });
    holder.appendChild(bar);
    wrap = buildControl(field, valueFor(node, field), makeResponsiveOnChange(node, field, mobileKey));
    holder.appendChild(wrap);
    body.appendChild(holder);
  } else {
    wrap = buildControl(field, valueFor(node, field), makeOnChange(node, field));
    body.appendChild(wrap);
  }
  if (field.required && isEmptyValue(node, field)) wrap.classList.add('req-missing');
  syncers.push({ wrap: wrap, field: field });
}

/* "+ Add child" for containers: the select offers the legal child types
   (child_kinds, else every non-container type). */
function renderAddChild(host, node) {
  var legal = childTypesFor(node.type);
  if (!legal || !legal.length) return;
  var kids = Array.isArray(node.children) ? node.children : [];
  var maxC = maxChildrenFor(node.type);
  var full = (maxC > 0 && kids.length >= maxC);

  var row = mkEl('div', 'insp-addchild');
  row.appendChild(mkEl('span', 'fld-label', '+ add child'));
  var sel = mkEl('select', 'field');
  for (var i = 0; i < legal.length; i++) {
    var o = mkEl('option');
    setAttr(o, 'value', String(legal[i]));
    o.textContent = typeLabel(legal[i]);
    sel.appendChild(o);
  }
  var btn = mkEl('button', 'card-ctrl');
  btn.textContent = 'Add';
  if (full) { sel.disabled = true; btn.disabled = true; }
  btn.addEventListener('click', function () {
    var t = val(sel);
    if (!t) return;
    controller.addChild(node.id, t);
  });
  row.appendChild(sel);
  row.appendChild(btn);
  if (full) row.appendChild(mkEl('span', 'fld-help', 'child limit reached (' + String(maxC) + ')'));
  host.appendChild(row);
}