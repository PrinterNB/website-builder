import { mkEl, setAttr, FRAME, STAGE_LAYER } from '../js/dom.js';
import { S } from '../js/state.js';
import { showTab } from '../js/chrome.js';
import { getRect } from './bridge.js';
import { on as onBridge, post } from './bridge.js';
import * as controller from './controller.js';

/* ---------- the floating block toolbar (editor chrome, never in the frame) ---------- */

/* Lives in #toolbar-layer, which is inset:0 over #stage, so its coordinates are
   stage-relative. The frame reports block rects in its OWN viewport, so every
   placement has to translate through the frame's box and its layout scale. */

var bar = null;
var undoBtn = null;
var built = false;

/* The same 20x20 icon vocabulary as icons.js, kept local: these are chrome
   glyphs, not block types. */
var GLYPHS = {
  undo: '<path d="M8 5L4 9l4 4M4 9h8a4 4 0 0 1 0 8H9"/>',
  dup: '<rect x="7" y="7" width="9" height="9" rx="1.5"/><path d="M13 4H4.5A1.5 1.5 0 0 0 3 5.5V13"/>',
  up: '<path d="M10 15V5M5 10l5-5 5 5"/>',
  down: '<path d="M10 5v10M5 10l5 5 5-5"/>',
  gear: '<circle cx="10" cy="10" r="2.6"/><path d="M10 3v2.4M10 14.6V17M3 10h2.4M14.6 10H17M5 5l1.7 1.7M13.3 13.3L15 15M15 5l-1.7 1.7M6.7 13.3L5 15"/>',
  trash: '<path d="M4 6h12M8 6V4.5h4V6M6 6l.8 10h6.4L14 6M9 9v4M11 9v4"/>'
};

function glyph(name) {
  var s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  setAttr(s, 'viewBox', '0 0 20 20');
  setAttr(s, 'aria-hidden', 'true');
  setAttr(s, 'fill', 'none');
  setAttr(s, 'stroke', 'currentColor');
  setAttr(s, 'stroke-width', '1.6');
  setAttr(s, 'stroke-linecap', 'round');
  setAttr(s, 'stroke-linejoin', 'round');
  s.innerHTML = GLYPHS[name] || '';
  return s;
}

function toolBtn(name, label, cls) {
  var b = mkEl('button');
  if (cls) b.className = cls;
  setAttr(b, 'type', 'button');
  setAttr(b, 'title', label);
  setAttr(b, 'aria-label', label);
  b.appendChild(glyph(name));
  return b;
}
function sep() { return mkEl('span', 'tb-sep'); }

function buildBar() {
  bar = mkEl('div', 'wb-toolbar');
  setAttr(bar, 'role', 'toolbar');
  setAttr(bar, 'aria-label', 'Selected block');
  setAttr(bar, 'hidden', '');

  undoBtn = toolBtn('undo', 'Undo (Cmd/Ctrl+Z)');
  var dup = toolBtn('dup', 'Duplicate (Cmd/Ctrl+D)');
  var up = toolBtn('up', 'Move up');
  var down = toolBtn('down', 'Move down');
  var gear = toolBtn('gear', 'Edit in the layers panel');
  var del = toolBtn('trash', 'Delete (Del)', 'danger');

  bar.appendChild(undoBtn);
  bar.appendChild(dup);
  bar.appendChild(sep());
  bar.appendChild(up);
  bar.appendChild(down);
  bar.appendChild(sep());
  bar.appendChild(gear);
  bar.appendChild(del);

  undoBtn.addEventListener('click', function () { controller.undo(); });
  dup.addEventListener('click', function () { selectedId() && controller.duplicateBlock(selectedId()); });
  up.addEventListener('click', function () { selectedId() && controller.moveBlockBy(selectedId(), -1); });
  down.addEventListener('click', function () { selectedId() && controller.moveBlockBy(selectedId(), 1); });
  gear.addEventListener('click', openLayers);
  del.addEventListener('click', function () { selectedId() && controller.deleteBlock(selectedId()); });

  if (STAGE_LAYER) STAGE_LAYER.appendChild(bar);
}

function selectedId() { return S.selectedId || null; }

function openLayers() {
  showTab('layers');
  var id = selectedId();
  if (!id) return;
  for (var i = 0; i < S.liveCards.length; i++) {
    var c = S.liveCards[i];
    /* rows carry the block id (nested rows have no idx), so the id is the
       primary match; selectedIdx is the legacy fallback */
    var hit = (c.id != null)
      ? (String(c.id) === String(id))
      : (S.selectedIdx != null && c.idx === S.selectedIdx);
    if (hit && c.root && c.root.scrollIntoView) {
      c.root.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      break;
    }
  }
}

/* Where the toolbar goes: the frame's box inside the stage, times the frame's
   layout scale (clientWidth is the CSS pixel width the runtime measured in),
   plus the block's rect. translate(-50%,-100%) in the CSS centres it above. */
function place() {
  if (!bar) return;
  var id = selectedId();
  if (!id || !FRAME || !STAGE_LAYER) { hide(); return; }
  var rect = getRect(id);
  if (!rect) { hide(); return; }
  var fr = FRAME.getBoundingClientRect();
  var sr = STAGE_LAYER.getBoundingClientRect();
  var cw = FRAME.clientWidth || fr.width || 1;
  var scale = fr.width / cw;
  var left = fr.left - sr.left + rect.x * scale + (rect.w * scale) / 2;
  var top = fr.top - sr.top + rect.y * scale - 8;
  bar.style.left = Math.round(left) + 'px';
  bar.style.top = Math.round(top) + 'px';
  if (undoBtn) undoBtn.disabled = !controller.canUndo();
  show();
}

function show() {
  if (!bar) return;
  if (bar.hasAttribute && bar.hasAttribute('hidden')) bar.removeAttribute('hidden');
  bar.style.visibility = 'visible';
}
function hide() {
  if (!bar) return;
  bar.style.visibility = 'hidden';
}

export function refreshToolbar() {
  if (!built) return;
  place();
}

export function initToolbar() {
  if (built) return;
  built = true;
  buildBar();
  /* the runtime measures on click, on scroll and on resize; the parent also
     needs its own resize listener because the frame's box moves independently */
  onBridge('wb:measure', function () { place(); });
  onBridge('wb:scroll', function () { place(); });
  onBridge('wb:select', function () { place(); });
  controller.onSelectionChange(function () { place(); });
  window.addEventListener('resize', function () { place(); });
  window.addEventListener('scroll', function () { place(); }, true);
}