import { mkEl, setAttr, setAttrGet, val, setStatus, isHexColor, DESIGN_BODY } from './dom.js';
import { S, markDirty, syncFields } from './state.js';
import { makeSelect, watch } from '../panels/controls/index.js';
import { schemaThemePresets, schemaSwatches } from './schema.js';
import { renderSidebar } from './sidebar.js';
import { scheduleThemePatch } from '../canvas/controller.js';

/* ---------- 6. site design: theme knobs + named presets ---------- */

/* Fallbacks for a schema-less boot; S.schema.theme_presets / .swatches win
   when /api/schema has loaded (same shape after schemaThemePresets/
   schemaSwatches normalize them). */
export var THEME_SWATCHES = [['#4f8b7e', 'pine (default)'], ['#5b8dbd', 'blue'], ['#b0566e', 'rose'],
                     ['#c19a55', 'amber'], ['#556b4f', 'moss'], ['#7a6f8f', 'violet']];

export var THEME_PRESETS = [
  ['Paper', { accent: '#4f8b7e', background: '#f9f9f7', text: '#1b1e20', font: 'sans', content_width: 760 }],
  ['Ink', { accent: '#3b5a8c', background: '#fbfbfa', text: '#14161a', font: 'serif', content_width: 700 }],
  ['Terracotta', { accent: '#b4543b', background: '#f7f1e8', text: '#2a211c', font: 'serif', content_width: 720 }],
  ['Forest', { accent: '#3f6f4e', background: '#f2f4ef', text: '#18241c', font: 'sans', content_width: 800 }],
  ['Slate', { accent: '#6b7f92', background: '#23262b', text: '#eceef1', font: 'sans', content_width: 820 }]
];

/* Resolved at CALL time, so a schema that lands after the first render is
   picked up by the next one (and by clicks on rows already on screen). */
export function activeSwatchList() { return schemaSwatches() || THEME_SWATCHES; }
export function activeThemePresetList() { return schemaThemePresets() || THEME_PRESETS; }

export function bindSwatchClick(swNode) {
  swNode.addEventListener('click', function (ev) {
    syncFields();
    S.model.theme.accent = swNode.getAttribute('data-color');
    S.dirty = true;
    markDirty();
    scheduleThemePatch();
    renderSidebar();
  });
}

export function renderSettings() {
  if (!DESIGN_BODY) return;
  DESIGN_BODY.innerHTML = '';
  if (!S.model) return;

  var theme = mkEl('div', 'theme');

  var swatches = activeSwatchList();
  var swLab = mkEl('span', 'field-label');
  swLab.textContent = 'accent — pick a swatch, or type a custom hex:';
  theme.appendChild(swLab);
  var swWrap = mkEl('div', 'swatches');
  for (var i = 0; i < swatches.length; i++) {
    var s = mkEl('button', 'swatch');
    setAttr(s, 'data-color', swatches[i][0]);
    s.style.background = swatches[i][0];
    var swTitle = mkEl('span');
    swTitle.textContent = swatches[i][1];
    s.appendChild(swTitle);
    if (S.model.theme.accent === swatches[i][0]) setAttr(s, 'data-active', '1');
    bindSwatchClick(s);
    swWrap.appendChild(s);
  }
  theme.appendChild(swWrap);

  var hexIn = mkEl('input', 'ta-hex');
  setAttr(hexIn, 'type', 'text');
  hexIn.value = String(S.model.theme.accent);
  var cAccent = function () {
    var v = val(hexIn).trim();
    if (!isHexColor(v)) {
      if (v !== '') setStatus('Hex refused', 'use #abc or #aabbcc (3–8 hex digits)');
      return;
    }
    S.model.theme.accent = v;
    scheduleThemePatch();
  };
  S.panelFields.push(cAccent);
  watch(hexIn, cAccent);
  theme.appendChild(hexIn);

  var bgLab = mkEl('span', 'field-label');
  bgLab.textContent = 'page background hex:';
  var bgIn = mkEl('input', 'ta-bg');
  setAttr(bgIn, 'type', 'text');
  bgIn.value = String(S.model.theme.background);
  var bgCommit = function () {
    var v = val(bgIn).trim();
    if (isHexColor(v)) { S.model.theme.background = v; scheduleThemePatch(); }
  };
  S.panelFields.push(bgCommit);
  watch(bgIn, bgCommit);
  theme.appendChild(bgLab); theme.appendChild(bgIn);

  var txLab = mkEl('span', 'field-label');
  txLab.textContent = 'body text hex:';
  var txIn = mkEl('input', 'ta-text');
  setAttr(txIn, 'type', 'text');
  txIn.value = String(S.model.theme.text);
  var txCommit = function () {
    var v = val(txIn).trim();
    if (isHexColor(v)) { S.model.theme.text = v; scheduleThemePatch(); }
  };
  S.panelFields.push(txCommit);
  watch(txIn, txCommit);
  theme.appendChild(txLab); theme.appendChild(txIn);

  var fLab = mkEl('span', 'field-label');
  fLab.textContent = 'font:';
  var fSel = makeSelect('', [['sans', 'sans'], ['serif', 'serif'], ['mono', 'mono']]);
  var fCommit = function () { S.model.theme.font = val(fSel); scheduleThemePatch(); };
  S.panelFields.push(fCommit);
  watch(fSel, fCommit);
  theme.appendChild(fLab); theme.appendChild(fSel);

  var wLab = mkEl('span', 'field-label');
  wLab.textContent = 'content width (480–1100):';
  var wRange = mkEl('input', 'ta-width');
  setAttr(wRange, 'type', 'range');
  setAttr(wRange, 'min', '480');
  setAttr(wRange, 'max', '1100');
  setAttr(wRange, 'value', String(Math.max(480, Math.min(1100, Number(S.model.theme.content_width) || 760))));
  var wCommit = function () {
    var n = Number(wRange.value);
    if (isFinite(n)) {
      S.model.theme.content_width = Math.max(480, Math.min(1100, Math.round(n)));
      scheduleThemePatch();
    }
  };
  S.panelFields.push(wCommit);
  watch(wRange, wCommit);
  theme.appendChild(wLab); theme.appendChild(wRange);

  DESIGN_BODY.appendChild(theme);

  /* named theme presets: one click applies a knob bundle (schema's
     theme_presets when loaded, else the client constants) */
  var presets = activeThemePresetList();
  var preWrap = mkEl('div', 'theme-preset-row');
  for (var pi = 0; pi < presets.length; pi++) {
    var bundle = presets[pi][1];
    var pbtn = mkEl('button', 'theme-preset');
    setAttr(pbtn, 'data-preset', String(pi));
    pbtn.appendChild(mkEl('span', 'tp-chip')).style.background = bundle.accent;
    pbtn.appendChild(mkEl('span', 'tp-chip')).style.background = bundle.background;
    pbtn.appendChild(mkEl('span', 'tp-chip')).style.background = bundle.text;
    var nm = mkEl('span');
    nm.textContent = presets[pi][0];
    pbtn.appendChild(nm);
    bindThemePreset(pbtn);
    preWrap.appendChild(pbtn);
  }
  DESIGN_BODY.appendChild(preWrap);
}
export function bindThemePreset(pbtn) {
  pbtn.addEventListener('click', function (ev) {
    var list = activeThemePresetList();
    var i = Number(setAttrGet(pbtn, 'data-preset'));
    if (isNaN(i) || i < 0 || i >= list.length) return;
    syncFields();
    var bundle = list[i][1];
    S.model.theme.accent = bundle.accent;
    S.model.theme.background = bundle.background;
    S.model.theme.text = bundle.text;
    S.model.theme.font = bundle.font;
    S.model.theme.content_width = bundle.content_width;
    S.dirty = true; markDirty();
    scheduleThemePatch();
    renderSidebar();
    setStatus('Theme applied', String(list[i][0]) + ' — accent · background · text · font · width');
  });
}