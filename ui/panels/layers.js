import { mkEl, setAttr, CARD_AREA } from '../js/dom.js';
import { S, currentPage } from '../js/state.js';
import { typeLabel, blockIcon } from '../js/icons.js';
import { isContainerType } from '../js/schema.js';
import * as bridge from '../canvas/bridge.js';
import * as controller from '../canvas/controller.js';

/* ---------- the layers list: the page's block tree, indented ---------- */

/* Renders into #b-structure (the Layers tab) as its own .layers-list child,
   so the inspector root that lives beside it survives a rebuild. Each row:
   icon + schema type label + up/down/delete; click selects (the controller
   paints the canvas selection through the bridge). Containers recurse into
   their children. Rows register in S.liveCards so controller.paintCards()
   can move the .selected class without a rebuild. */

export function renderLayers() {
  if (!CARD_AREA) return;
  var list = ensureList();
  list.innerHTML = '';
  S.liveCards = [];
  S.dragFrom = null;
  S.dragHover = null;
  var pg = currentPage();
  var blocks = (pg && Array.isArray(pg.blocks)) ? pg.blocks : [];
  if (!blocks.length) {
    list.appendChild(mkEl('div', 'layer-empty',
      'This page has no blocks yet — add elements from the Add tab.'));
    return;
  }
  for (var i = 0; i < blocks.length; i++) {
    renderRow(list, blocks[i], null, i, 0);
  }
}

/* #b-structure holds [.layers-list, .insp-root]; the list is always first. */
function ensureList() {
  var first = CARD_AREA.firstChild;
  if (first && String(first.className || '').indexOf('layers-list') >= 0) return first;
  var d = mkEl('div', 'layers-list');
  CARD_AREA.insertBefore(d, first || null);
  return d;
}

function renderRow(list, node, parentId, topIdx, depth) {
  if (!node || typeof node !== 'object') return;
  var type = (typeof node.type === 'string') ? node.type : 'unknown';
  var id = (typeof node.id === 'string') ? node.id : null;

  var row = mkEl('div', 'layer-row');
  setAttr(row, 'data-depth', String(depth));
  if (id) setAttr(row, 'data-id', id);
  row.style.paddingLeft = (6 + depth * 14) + 'px';

  var pick = mkEl('button', 'layer-pick');
  pick.type = 'button';
  pick.title = 'Select this block';
  pick.appendChild(blockIcon(type));
  pick.appendChild(mkEl('span', 'layer-label', typeLabel(type)));
  if (isContainerType(type)) pick.appendChild(mkEl('span', 'layer-tag', 'container'));
  row.appendChild(pick);

  var ctl = mkEl('span', 'layer-ctl');
  var up = mkEl('button', 'card-ctrl layer-btn');
  up.type = 'button';
  up.textContent = '↑';
  up.title = 'Move up';
  up.setAttribute('aria-label', 'Move up');
  var dn = mkEl('button', 'card-ctrl layer-btn');
  dn.type = 'button';
  dn.textContent = '↓';
  dn.title = 'Move down';
  dn.setAttribute('aria-label', 'Move down');
  var del = mkEl('button', 'card-ctrl layer-btn layer-del');
  del.type = 'button';
  del.textContent = '✕';
  del.title = 'Delete';
  del.setAttribute('aria-label', 'Delete');
  ctl.appendChild(up);
  ctl.appendChild(dn);
  ctl.appendChild(del);
  row.appendChild(ctl);

  if (id) {
    up.addEventListener('click', function (ev) {
      ev.stopPropagation();
      controller.moveChild(parentId, id, -1);
    });
    dn.addEventListener('click', function (ev) {
      ev.stopPropagation();
      controller.moveChild(parentId, id, 1);
    });
    del.addEventListener('click', function (ev) {
      ev.stopPropagation();
      controller.deleteBlock(id);
    });
    row.addEventListener('click', function () {
      controller.setSelection([id]);
      /* setSelection updates the editor side; this is what tells the frame
         to paint its own selection highlight (same hop the old cards used) */
      bridge.post({ t: 'wb:select', ids: [id] });
    });
  } else {
    up.disabled = true;
    dn.disabled = true;
    del.disabled = true;
  }

  list.appendChild(row);
  if (id) {
    S.liveCards.push({
      root: row, id: id, idx: (parentId == null) ? topIdx : null,
      uiFields: [], rowCommits: [], block: node
    });
  }

  if (isContainerType(type)) {
    var kids = Array.isArray(node.children) ? node.children : [];
    if (!kids.length) {
      var hint = mkEl('div', 'layer-row layer-hint');
      hint.style.paddingLeft = (6 + (depth + 1) * 14) + 'px';
      hint.textContent = '(empty — add a child from the inspector)';
      list.appendChild(hint);
    }
    for (var k = 0; k < kids.length; k++) {
      renderRow(list, kids[k], id, null, depth + 1);
    }
  }
}