import { mkEl, setAttr, val, setStatus, slugProblem, PAGE_BODY, PAGE_DATALIST, ASSET_DATALIST } from './dom.js';
import { S, currentPage, indexOfPage, pageKeys, markDirty, syncFields, blankPage } from './state.js';
import { renderCards } from './cards.js';
import { refreshPreview } from './preview.js';
import { renderSidebar } from './sidebar.js';
import { createPanel } from './menus.js';
import { commit } from '../canvas/controller.js';

/* ---------- 5. pages rail + page ops ---------- */

export function refreshPageOptions() {
  PAGE_DATALIST.innerHTML = '';
  var keys = pageKeys();
  for (var i = 0; i < keys.length; i++) {
    var o = mkEl('option');
    setAttr(o, 'value', keys[i]);
    PAGE_DATALIST.appendChild(o);
  }
}
export function refreshAssetOptions() {
  ASSET_DATALIST.innerHTML = '';
  var names = [];
  if (S.model && S.model.assets) for (var k in S.model.assets) names.push(k);
  for (var u in S.uploadedNames) names.push(u);
  names.sort();
  for (var i = 0; i < names.length; i++) {
    var o = mkEl('option');
    setAttr(o, 'value', names[i]);
    ASSET_DATALIST.appendChild(o);
  }
}

export function bindPageClick(btnNode) {
  btnNode.addEventListener('click', function (ev) {
    switchPage(btnNode.getAttribute('data-key'));
  });
}

export function renderPagesSection() {
  if (!PAGE_BODY) return;
  PAGE_BODY.innerHTML = '';
  if (!S.model) return;

  var cur = mkEl('div', 'pg-current');
  var pg = currentPage();
  if (pg) {
    cur.appendChild(mkEl('b')).textContent = 'Current page: ' + String(pg.title);
    var kc = mkEl('code', 'pg-code');
    kc.textContent = ' (' + String(pg.key) + ')';
    if (pg.key === 'home') {
      var ih = mkEl('span', 'pg-index-hint');
      ih.textContent = ' (index.html)';
      cur.appendChild(ih);
    }
    cur.appendChild(kc);
  }
  PAGE_BODY.appendChild(cur);

  var list = mkEl('div', 'pg-list');
  for (var i = 0; i < S.model.pages.length; i++) {
    var p = S.model.pages[i];
    var b = mkEl('button', 'pg-item' + (p.key === S.currentKey ? ' pg-current-btn' : ''));
    setAttr(b, 'data-key', String(p.key));
    b.appendChild(mkEl('span')).textContent = String(p.title);
    var code = mkEl('code', 'pg-code');
    code.textContent = ' ' + String(p.key);
    b.appendChild(code);
    if (p.key === 'home') {
      var hint = mkEl('span', 'pg-index-hint');
      hint.textContent = ' (index.html)';
      b.appendChild(hint);
    }
    bindPageClick(b);
    list.appendChild(b);
  }
  PAGE_BODY.appendChild(list);
}

export function switchPage(key) {
  if (!S.model || indexOfPage(key) < 0) return;
  S.currentKey = key;
  S.selectedIdx = null;
  S.selectedId = null;
  renderSidebar();
  renderCards();
  refreshPreview();
  setStatus('Switched', 'preview + cards now show page "' + key + '"');
}

export function renderPageOps() {
  if (!PAGE_BODY) return;
  var pg = currentPage();
  if (!pg) return;

  var addF = mkEl('div', 'pg-add-form');
  addF.appendChild(mkEl('div', 'pg-rule')).textContent = 'key: ';
  var ruleCode = mkEl('code');
  ruleCode.textContent = '^[a-z][a-z0-9-]{0,31}$';
  addF.appendChild(ruleCode);
  addF.appendChild(mkEl('span')).textContent = ' (unique, max 32) · title:';
  var keyIn = mkEl('input', 'ap-key');
  setAttr(keyIn, 'type', 'text');
  var titleIn = mkEl('input', 'ap-title');
  setAttr(titleIn, 'type', 'text');
  var apBtn = mkEl('button', 'ap-apply');
  apBtn.textContent = 'Add page';
  apBtn.addEventListener('click', function () {
    var k = val(keyIn).trim();
    var t = val(titleIn).trim();
    var prob = slugProblem(k);
    if (!prob && pageKeys().indexOf(k) >= 0) prob = 'key already used by another page';
    if (prob) { setStatus('Add page refused', prob + ' — fix the form and click again'); return; }
    syncFields();
    commit('page:add', function () {
      S.model.pages.push(blankPage(k, t === '' ? k : t));
      S.currentKey = k;
      S.selectedIdx = null;
      S.selectedId = null;
    }, { patch: 'main' });
    renderSidebar(); renderCards(); refreshPreview();
    setStatus('Added page', k + ' (' + (t === '' ? k : t) + ') is now the current page');
  });
  addF.appendChild(keyIn); addF.appendChild(titleIn); addF.appendChild(apBtn);
  PAGE_BODY.appendChild(addF);

  var rn = mkEl('div', 'rn-form');
  rn.appendChild(mkEl('div')).textContent = 'Rename "' + String(pg.key) + '" — display title only; URL key stays "' + String(pg.key) + '".';
  var rnNew = mkEl('input', 'rn-new');
  setAttr(rnNew, 'type', 'text');
  rnNew.value = String(pg.title);
  var rnApply = mkEl('button', 'rn-apply');
  rnApply.textContent = 'Apply';
  rnApply.addEventListener('click', function () {
    var v = val(rnNew).trim();
    if (v === '') { setStatus('Rename refused', 'title must not be empty'); return; }
    syncFields();
    pg.title = v;
    S.dirty = true; markDirty();
    renderSidebar();
    setStatus('Renamed page', String(pg.key) + ' title → "' + v + '"');
  });
  rn.appendChild(rnNew); rn.appendChild(rnApply);
  PAGE_BODY.appendChild(rn);

  var ck = mkEl('div', 'ck-form');
  ck.appendChild(mkEl('div')).textContent = 'Change URL key from "' + String(pg.key) + '" to:';
  var ckNew = mkEl('input', 'ck-new');
  setAttr(ckNew, 'type', 'text');
  var ckApply = mkEl('button', 'ck-apply');
  ckApply.textContent = 'Rename key';
  var ckLive = mkEl('div', 'ck-key-ok');
  function refreshCkLive() {
    ckLive.innerHTML = '';
    var v = val(ckNew).trim();
    if (v === pg.key) { ckLive.appendChild(mkEl('span')).textContent = 'same as current key — nothing to do.'; return; }
    var prob = slugProblem(v);
    if (prob) { ckLive.appendChild(mkEl('span', 'err')).textContent = 'invalid: ' + prob; return; }
    if (pageKeys().indexOf(v) >= 0) { ckLive.appendChild(mkEl('span', 'err')).textContent = 'already used by another page.'; return; }
    ckLive.appendChild(mkEl('span', 'ok')).textContent = 'valid key — buttons, block links and (to:…) links will be swept over.';
  }
  refreshCkLive();
  ckApply.addEventListener('click', function () {
    var v = val(ckNew).trim();
    if (v === pg.key) return;
    var prob = slugProblem(v);
    if (prob) { setStatus('Change URL key refused', prob); return; }
    if (pageKeys().indexOf(v) >= 0) { setStatus('Change URL key refused', 'key "' + v + '" already used by another page'); return; }
    var res = renamePageKey(String(pg.key), v);
    if (!res.ok) { setStatus('Change URL key refused', res.error); return; }
    setStatus('Page key renamed', res.swept + ' references swept to "' + v + '"');
  });
  ck.appendChild(ckNew); ck.appendChild(ckApply); ck.appendChild(ckLive);
  PAGE_BODY.appendChild(ck);

  var mv = mkEl('div', 'pg-move-form');
  var upP = mkEl('button', 'pg-move-up');
  upP.textContent = 'page up';
  upP.addEventListener('click', function () { movePage(-1); });
  var dnP = mkEl('button', 'pg-move-down');
  dnP.textContent = 'page down';
  dnP.addEventListener('click', function () { movePage(1); });
  mv.appendChild(upP); mv.appendChild(dnP);
  PAGE_BODY.appendChild(mv);

  var delWrap = mkEl('div', 'del-form');
  var delBtn = mkEl('button', 'del-page');
  delBtn.textContent = 'Delete this page…';
  delBtn.addEventListener('click', function () {
    openConfirm(PAGE_BODY,
      'Delete page "' + String(pg.key) + '" (' + String(pg.title) + ') now? All buttons, block links and paragraph links pointing at it are dropped. This cannot be undone.',
      function () {
        var res = deletePage(String(pg.key));
        if (!res.ok) setStatus('Delete page refused', res.error);
      });
  });
  delWrap.appendChild(delBtn);
  PAGE_BODY.appendChild(delWrap);

  var hp = mkEl('div', 'ovr-header');
  PAGE_BODY.appendChild(hp);
  createPanel(hp, {
    container: hp, kind: 'header', field: 'header_override', page: true, pageObj: pg,
    label: 'Header override',
    getObj: function () { return pg.header_override; }
  });
  var fp = mkEl('div', 'ovr-footer');
  PAGE_BODY.appendChild(fp);
  createPanel(fp, {
    container: fp, kind: 'text', field: 'footer_override', page: true, pageObj: pg,
    label: 'Footer override',
    getObj: function () { return pg.footer_override; }
  });
}

export function movePage(dir) {
  if (!S.model || S.currentKey == null) return;
  var i = indexOfPage(S.currentKey);
  if (i < 0) return;
  var j = i + dir;
  if (j < 0 || j >= S.model.pages.length) {
    setStatus('Move page refused', '"' + S.currentKey + '" is already at the ' + (dir > 0 ? 'bottom' : 'top') + ' of the menu order');
    return;
  }
  syncFields();
  var sp = S.model.pages.splice(i, 1)[0];
  S.model.pages.splice(j, 0, sp);
  S.dirty = true; markDirty();
  renderSidebar();
  refreshPreview();
  setStatus('Page reordered', '"' + S.currentKey + '" moved to position ' + (j + 1) + ' of ' + S.model.pages.length);
}

export function openConfirm(container, message, onYes) {
  var box = mkEl('div', 'confirm-box');
  box.appendChild(mkEl('div')).textContent = message;
  var yesBtn = mkEl('button', 'yes-btn');
  yesBtn.textContent = 'Yes, confirm';
  var noBtn = mkEl('button', 'no-btn');
  noBtn.textContent = 'Cancel';
  yesBtn.addEventListener('click', function () { box.remove(); onYes(); });
  noBtn.addEventListener('click', function () { box.remove(); });
  box.appendChild(yesBtn);
  box.appendChild(noBtn);
  container.appendChild(box);
}

export function renamePageKey(oldKey, newKey) {
  syncFields();
  var pg = currentPage();
  if (!pg || pg.key !== oldKey) return { ok: false, error: 'the page being renamed is no longer selected' };
  var prob = slugProblem(newKey);
  if (prob) return { ok: false, error: prob };
  if (pageKeys().indexOf(newKey) >= 0) return { ok: false, error: 'key "' + newKey + '" already used by another page' };

  var swept = 0;

  function sweepButtons(arr, apply) {
    if (!Array.isArray(arr)) return;
    for (var i = 0; i < arr.length; i++) {
      var b = arr[i];
      if (b && typeof b === 'object' && b.to === oldKey) { apply(b); swept += 1; }
    }
  }
  sweepButtons(S.model.header.buttons, function (b) { b.to = newKey; });
  sweepButtons(S.model.footer.buttons, function (b) { b.to = newKey; });
  for (var i = 0; i < S.model.pages.length; i++) {
    var p = S.model.pages[i];
    if (p.header_override) sweepButtons(p.header_override.buttons, function (b) { b.to = newKey; });
    if (p.footer_override) sweepButtons(p.footer_override.buttons, function (b) { b.to = newKey; });
    if (!Array.isArray(p.blocks)) continue;
    for (var bi = 0; bi < p.blocks.length; bi++) {
      var blk = p.blocks[bi];
      if (!blk || typeof blk !== 'object') continue;
      var pr = (blk.props && typeof blk.props === 'object') ? blk.props : blk;
      if (typeof pr.to === 'string' && pr.to === oldKey) { pr.to = newKey; swept += 1; }
      if (blk.type === 'paragraph' && typeof pr.text === 'string' && pr.text.indexOf('(to:' + oldKey + ')') >= 0) {
        pr.text = pr.text.split('(to:' + oldKey + ')').join('(to:' + newKey + ')');
        swept += 1;
      }
    }
  }

  pg.key = newKey;
  S.dirty = true; markDirty();
  renderSidebar();
  renderCards();
  refreshPreview();
  refreshPageOptions();
  return { ok: true, swept: swept };
}

export function deletePage(oldKey) {
  syncFields();
  if (S.model.pages.length <= 1) return { ok: false, error: 'refusing to delete the last remaining page' };
  var idx = indexOfPage(oldKey);
  if (idx < 0) return { ok: false, error: 'page not found' };
  var pg = S.model.pages[idx];
  if (pg.key !== S.currentKey) return { ok: false, error: 'only the current page can be deleted' };

  var dropped = 0;
  var linkRe = new RegExp('\\[([^\\]]*)\\]\\(to:' + oldKey + '\\)', 'g');

  /* the whole sweep is one undoable step */
  commit('page:delete', function () {
    function keepOnly(arr) {
      if (!Array.isArray(arr)) return;
      var kept = [];
      for (var i = 0; i < arr.length; i++) {
        var b = arr[i];
        if (b && typeof b === 'object' && b.to === oldKey) { dropped += 1; continue; }
        kept.push(b);
      }
      arr.length = kept.length;
      for (var k = 0; k < kept.length; k++) arr[k] = kept[k];
    }
    keepOnly(S.model.header.buttons);
    keepOnly(S.model.footer.buttons);
    for (var i = 0; i < S.model.pages.length; i++) {
      var p = S.model.pages[i];
      if (p.header_override) keepOnly(p.header_override.buttons);
      if (p.footer_override) keepOnly(p.footer_override.buttons);
      if (!Array.isArray(p.blocks)) continue;
      var keptBlocks = [];
      for (var bi = 0; bi < p.blocks.length; bi++) {
        var blk = p.blocks[bi];
        var dpr = (blk && blk.props && typeof blk.props === 'object') ? blk.props : blk;
        if (blk && typeof blk === 'object' && dpr && typeof dpr.to === 'string' && dpr.to === oldKey) { dropped += 1; continue; }
        if (blk && blk.type === 'paragraph' && dpr && typeof dpr.text === 'string' && dpr.text.indexOf('(to:' + oldKey + ')') >= 0) {
          dpr.text = dpr.text.replace(linkRe, '$1');
          dropped += 1;
        }
        keptBlocks.push(blk);
      }
      p.blocks = keptBlocks;
    }

    S.model.pages.splice(idx, 1);
    S.currentKey = S.model.pages[0].key;
    S.selectedIdx = null;
    S.selectedId = null;
  }, { patch: 'main' });

  renderSidebar();
  renderCards();
  refreshPreview();
  refreshPageOptions();
  setStatus('Page deleted', '"' + oldKey + '" removed — ' + dropped + ' references dropped');
  return { ok: true, dropped: dropped };
}