import { deepCopy } from './dom.js';
import { S, pageKeys, firstAsset, firstAssetNames } from './state.js';

/* ---------- schema accessors ---------- */

/* GET /api/schema is the single source of truth for types, fields, presets,
   theme presets and swatches. Every accessor here falls back to a client
   constant (or null) when the schema has not loaded, so the editor keeps
   working against an unreachable server. */

var CONTAINER_FALLBACK = ['section', 'container', 'columns', 'column'];

export function schemaTypes() {
  return (S.schema && Array.isArray(S.schema.types)) ? S.schema.types : null;
}

export function typeSpec(type) {
  var st = schemaTypes();
  if (!st || type == null) return null;
  for (var i = 0; i < st.length; i++) if (st[i] && st[i].type === type) return st[i];
  return null;
}

export function fieldsFor(type) {
  var s = typeSpec(type);
  return (s && Array.isArray(s.fields)) ? s.fields : [];
}

export function isContainerType(type) {
  var s = typeSpec(type);
  if (s) return !!s.container;
  return CONTAINER_FALLBACK.indexOf(type) >= 0;
}

/* Legal child types for a container: child_kinds when the schema pins them,
   otherwise every non-container type. Null when there is no schema at all. */
export function childTypesFor(parentType) {
  var s = typeSpec(parentType);
  if (s && Array.isArray(s.child_kinds) && s.child_kinds.length) return s.child_kinds.slice();
  var st = schemaTypes();
  if (!st) return null;
  var out = [];
  for (var i = 0; i < st.length; i++) {
    if (st[i] && !st[i].container) out.push(st[i].type);
  }
  return out;
}

export function maxChildrenFor(type) {
  var s = typeSpec(type);
  return (s && typeof s.max_children === 'number') ? s.max_children : 0;
}

/* Add-panel grouping: rows by schema `group`, group order = the lowest member
   order first, type order within a group by `order`. Null without a schema. */
export function typeGroups() {
  var st = schemaTypes();
  if (!st) return null;
  var byGroup = {};
  var names = [];
  for (var i = 0; i < st.length; i++) {
    var t = st[i];
    if (!t || !t.type) continue;
    var g = String(t.group || 'Other');
    if (!byGroup[g]) {
      byGroup[g] = { group: g, minOrder: orderOf(t), types: [] };
      names.push(g);
    }
    byGroup[g].types.push(t);
    var o = orderOf(t);
    if (o < byGroup[g].minOrder) byGroup[g].minOrder = o;
  }
  var out = [];
  for (var n = 0; n < names.length; n++) out.push(byGroup[names[n]]);
  out.sort(function (a, b) { return a.minOrder - b.minOrder; });
  for (var k = 0; k < out.length; k++) {
    out[k].types.sort(function (a, b) { return orderOf(a) - orderOf(b); });
  }
  return out;
}
function orderOf(t) {
  var n = Number(t && t.order);
  return isFinite(n) ? n : 1000;
}

/* Preset/theme-preset/swatch lists: the schema shape normalized to what the
   client constants already use, or null to fall back. */
export function schemaPresets() {
  return (S.schema && Array.isArray(S.schema.presets)) ? S.schema.presets : null;
}
export function schemaThemePresets() {
  var tp = (S.schema && Array.isArray(S.schema.theme_presets)) ? S.schema.theme_presets : null;
  if (!tp) return null;
  var out = [];
  for (var i = 0; i < tp.length; i++) {
    if (tp[i] && tp[i].theme && typeof tp[i].theme === 'object') {
      out.push([String(tp[i].name || tp[i].id || ('preset ' + (i + 1))), tp[i].theme]);
    }
  }
  return out.length ? out : null;
}
export function schemaSwatches() {
  var sw = (S.schema && Array.isArray(S.schema.swatches)) ? S.schema.swatches : null;
  if (!sw) return null;
  var out = [];
  for (var i = 0; i < sw.length; i++) {
    if (sw[i] && sw[i].color) out.push([String(sw[i].color), String(sw[i].name || '')]);
  }
  return out.length ? out : null;
}

/* The server's default sentinels (registry/defaults.py), resolved client-side:
   __firstPageKey -> first page key, __firstAsset -> first asset name,
   __firstAssets -> up to three asset names, __now -> an ISO timestamp. */
export function resolveDefault(v) {
  if (typeof v === 'string') {
    if (v === '__firstAsset') return firstAsset();
    if (v === '__firstAssets') return firstAssetNames(3);
    if (v === '__now') return new Date().toISOString();
    var out = v;
    if (out.indexOf('__firstPageKey') >= 0) {
      var firstKey = pageKeys().length ? pageKeys()[0] : (S.currentKey || 'home');
      out = out.split('__firstPageKey').join(firstKey);
    }
    return out;
  }
  if (Array.isArray(v)) {
    var arr = [];
    for (var i = 0; i < v.length; i++) arr.push(resolveDefault(v[i]));
    return arr;
  }
  if (v && typeof v === 'object') {
    var o = {};
    for (var k in v) if (Object.prototype.hasOwnProperty.call(v, k)) o[k] = resolveDefault(v[k]);
    return o;
  }
  return v;
}

/* Fresh props for a type from the schema's field defaults (a null default is
   the kind's zero value and stays out of props). Null without a schema. */
export function defaultPropsForType(type) {
  var s = typeSpec(type);
  if (!s) return null;
  var fs = fieldsFor(type);
  var props = {};
  for (var i = 0; i < fs.length; i++) {
    var f = fs[i];
    if (!f || !f.key) continue;
    if (f.default === undefined || f.default === null) continue;
    props[f.key] = resolveDefault(deepCopy(f.default));
  }
  return props;
}