import { mkEl, setAttr, setAttrGet, val, setStatus, deepCopy, blockName, DESIGN_BODY2 } from './dom.js';
import { S, currentPage, markDirty, syncFields } from './state.js';
import { insertBlocks } from './add.js';
import { renderSidebar } from './sidebar.js';

/* ---------- 7. my designs: save selected blocks, re-add them later ---------- */

export function renderDesigns() {
  if (!DESIGN_BODY2) return;
  DESIGN_BODY2.innerHTML = '';
  if (!S.model) return;

  var form = mkEl('div', 'design-form');
  form.appendChild(mkEl('div', 'panel-note')).textContent =
    'Name it, tick the blocks to keep on the current page, then save. Saved designs live in model.designs and can be re-added to any page.';
  var nameIn = mkEl('input', 'design-name');
  setAttr(nameIn, 'type', 'text');
  nameIn.value = '';
  form.appendChild(mkEl('span', 'field-label')).textContent = 'design name:';
  form.appendChild(nameIn);

  var pg = currentPage();
  var pickWrap = mkEl('div', 'design-pick');
  if (pg) {
    for (var bi = 0; bi < pg.blocks.length; bi++) {
      var pick = mkEl('button', 'pick');
      setAttr(pick, 'data-idx', String(bi));
      setAttr(pick, 'data-on', '0');
      pick.appendChild(mkEl('span')).textContent = '#' + (bi + 1) + ' ' + blockName(pg.blocks[bi]);
      pickWrap.appendChild(pick);
    }
  }
  form.appendChild(pickWrap);
  form.appendChild(mkEl('div', 'panel-note')).textContent = 'Nothing ticked = save every block on this page.';

  var saveBtn = mkEl('button', 'design-save pg-add');
  saveBtn.textContent = 'Save design';
  saveBtn.addEventListener('click', function () {
    var name = val(nameIn).trim();
    if (name === '') { setStatus('Save design refused', 'give the design a name first'); return; }
    if (name.length > 40) { setStatus('Save design refused', 'design name must be at most 40 characters (server cap)'); return; }
    syncFields();
    var page = currentPage();
    if (!page) { setStatus('Save design refused', 'no page selected'); return; }
    var chosen = [];
    for (var q = 0; q < pickWrap.children.length; q++) {
      var pk = pickWrap.children[q];
      if ((pk.getAttribute('data-on') || '0') === '1') chosen.push(Number(pk.getAttribute('data-idx')));
    }
    chosen.sort();
    var blocksOut = [];
    if (!chosen.length) {
      blocksOut = deepCopy(page.blocks) || [];
    } else {
      for (var ci = 0; ci < chosen.length; ci++) {
        var at = chosen[ci];
        if (at >= 0 && at < page.blocks.length) blocksOut.push(deepCopy(page.blocks[at]));
      }
    }
    S.model.designs.push({ name: name, blocks: blocksOut });
    S.dirty = true; markDirty();
    renderSidebar();
    setStatus('Design saved', '"' + name + '" stored with ' + blocksOut.length + ' block(s) at model.designs');
  });
  form.appendChild(saveBtn);
  DESIGN_BODY2.appendChild(form);

  var picks = pickWrap;
  for (var pi2 = 0; pi2 < picks.children.length; pi2++) {
    var pickBtn = picks.children[pi2];
    bindPickToggle(pickBtn, picks);
  }

  var list = S.model.designs;
  for (var di = 0; di < list.length; di++) {
    var d = list[di];
    if (!d || typeof d !== 'object') continue;
    var card = mkEl('div', 'design-card');
    setAttr(card, 'data-design-idx', String(di));
    var titleEl = mkEl('span', 'design-title');
    titleEl.textContent = String(d.name);
    card.appendChild(titleEl);
    var cnt = mkEl('span', 'design-count');
    cnt.textContent = (Array.isArray(d.blocks) ? d.blocks.length : 0) + ' blocks';
    card.appendChild(cnt);
    var types = mkEl('span', 'design-types');
    var namesArr = [];
    if (Array.isArray(d.blocks)) for (var bi2 = 0; bi2 < d.blocks.length; bi2++) namesArr.push(blockName(d.blocks[bi2]));
    types.textContent = namesArr.join(' · ');
    card.appendChild(types);
    var ctl = mkEl('div', 'design-ctl');
    var addBtn = mkEl('button', 'design-import');
    addBtn.textContent = 're-add to this page';
    bindDesignReAdd(addBtn, card);
    ctl.appendChild(addBtn);
    var delBtn2 = mkEl('button', 'del');
    delBtn2.textContent = 'delete';
    bindDesignDelete(delBtn2, card);
    ctl.appendChild(delBtn2);
    card.appendChild(ctl);
    DESIGN_BODY2.appendChild(card);
  }
}
export function bindPickToggle(pickBtn, wrap) {
  pickBtn.addEventListener('click', function (ev) {
    var on = (pickBtn.getAttribute('data-on') || '0') === '1';
    setAttr(pickBtn, 'data-on', on ? '0' : '1');
  });
}
export function bindDesignReAdd(btn, card) {
  btn.addEventListener('click', function () {
    if (!S.model) return;
    var i = Number(setAttrGet(card, 'data-design-idx'));
    if (isNaN(i) || i < 0 || i >= S.model.designs.length) { setStatus('Re-add refused', 'this design moved — refresh the panel'); return; }
    var d = S.model.designs[i];
    if (!d || !Array.isArray(d.blocks)) { setStatus('Re-add refused', 'design has no blocks'); return; }
    var made = deepCopy(d.blocks) || [];
    var n = insertBlocks(made, 'Design re-added');
    if (n === 0) setStatus('Re-add refused', 'design has no blocks to insert');
  });
}
export function bindDesignDelete(btn, card) {
  btn.addEventListener('click', function () {
    if (!S.model) return;
    var i = Number(setAttrGet(card, 'data-design-idx'));
    if (isNaN(i) || i < 0 || i >= S.model.designs.length) return;
    syncFields();
    S.model.designs.splice(i, 1);
    S.dirty = true; markDirty();
    renderSidebar();
    setStatus('Design deleted', 'that design was removed — ' + S.model.designs.length + ' left in model.designs');
  });
}