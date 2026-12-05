import { mkEl, setAttr, setAttrGet, val, deepCopy, setStatus, slugProblem, MENU_BODY } from './dom.js';
import { S, pageKeys, markDirty, syncFields, setToFields, isButtonShape } from './state.js';
import { watch, ceDiv } from '../panels/controls/index.js';
import { scheduleMainPatch } from '../canvas/controller.js';

/* ---------- menu: site header/footer links + header/footer text ---------- */

/* Header and footer text render INSIDE the page (the frame's <header> /
   <footer>), so every menu commit that touches them owes the canvas a
   wb:patch-main. Wrapping the commit fn here keeps it in one place. */
export function trackMain(fn) {
  if (typeof fn !== 'function') return fn;
  return function () {
    var r = fn();
    scheduleMainPatch();
    return r;
  };
}

export function redrawPanel(cfg) {
  var c = cfg.container;
  c.innerHTML = '';
  cfg.rowCommits = [];
  var obj = cfg.getObj();

  var head = mkEl('div', 'panel-head');
  var title = mkEl('span', 'panel-title');
  title.textContent = cfg.label;
  head.appendChild(title);

  if (cfg.page) {
    if (obj === null) {
      var ebtn = mkEl('button', 'panel-btn edit-btn');
      ebtn.textContent = 'Edit override (copies site)';
      ebtn.addEventListener('click', function () {
        syncFields();
        var src = (cfg.field === 'header') ? S.model.header : S.model.footer;
        cfg.pageObj[cfg.field] = deepCopy(src);
        S.dirty = true; markDirty();
        scheduleMainPatch();
        redrawPanel(cfg);
      });
      head.appendChild(ebtn);
    } else {
      var ubtn = mkEl('button', 'panel-btn use-default-btn');
      ubtn.textContent = 'Use site default';
      ubtn.addEventListener('click', function () {
        syncFields();
        cfg.pageObj[cfg.field] = null;
        S.dirty = true; markDirty();
        scheduleMainPatch();
        redrawPanel(cfg);
      });
      head.appendChild(ubtn);
    }
  } else if (cfg.site) {
    var abtn = mkEl('button', 'panel-btn add-btn');
    abtn.textContent = '+ button';
    abtn.addEventListener('click', function () {
      syncFields();
      var o = cfg.getObj();
      if (!o) return;
      if (!Array.isArray(o.buttons)) o.buttons = [];
      var firstKey = pageKeys().length ? pageKeys()[0] : (S.currentKey || 'home');
      o.buttons.push({ label: 'Open', to: firstKey });
      S.dirty = true; markDirty();
      scheduleMainPatch();
      redrawPanel(cfg);
    });
    head.appendChild(abtn);
  }
  c.appendChild(head);

  if (obj === null) {
    var note = mkEl('div', 'panel-note');
    note.textContent = 'Currently uses the site-level ' + cfg.field + '. Click "Edit override" to start from a copy of it, then tweak per page.';
    c.appendChild(note);
    return;
  }

  buildPanelBody(c, cfg, obj);
}

export function buildPanelBody(container, cfg, obj) {
  if (cfg.kind === 'header') {
    var tLab = mkEl('span', 'field-label');
    tLab.textContent = 'title:';
    var tF = ceDiv();
    tF.innerText = String(obj.title == null ? '' : obj.title);
    var cT = trackMain(function () { obj.title = val(tF); });
    cfg.rowCommits.push(cT);
    watch(tF, cT);
    container.appendChild(tLab); container.appendChild(tF);

    var sLab = mkEl('span', 'field-label');
    sLab.textContent = 'subtitle:';
    var sF = ceDiv();
    sF.innerText = String(obj.subtitle == null ? '' : obj.subtitle);
    var cS = trackMain(function () { obj.subtitle = val(sF); });
    cfg.rowCommits.push(cS);
    watch(sF, cS);
    container.appendChild(sLab); container.appendChild(sF);

    var lLab = mkEl('span', 'field-label');
    lLab.textContent = 'logo asset (empty = none):';
    var lIn = mkEl('input', 'panel-field logo');
    setAttr(lIn, 'type', 'text');
    setAttr(lIn, 'list', 'asset-options');
    lIn.value = (obj.logo_asset == null) ? '' : String(obj.logo_asset);
    var cL = trackMain(function () {
      var v = val(lIn).trim();
      obj.logo_asset = (v === '') ? null : v;
    });
    cfg.rowCommits.push(cL);
    watch(lIn, cL);
    container.appendChild(lLab); container.appendChild(lIn);
  } else {
    var xLab = mkEl('span', 'field-label');
    xLab.textContent = 'footer text:';
    var xF = ceDiv();
    xF.innerText = String(obj.text == null ? '' : obj.text);
    var cX = trackMain(function () { obj.text = val(xF); });
    cfg.rowCommits.push(cX);
    watch(xF, cX);
    container.appendChild(xLab); container.appendChild(xF);
  }

  var blab = mkEl('span', 'field-label');
  blab.textContent = 'buttons:';
  container.appendChild(blab);
  if (!Array.isArray(obj.buttons)) obj.buttons = [];
  var rowsWrap = mkEl('div', 'brows');
  container.appendChild(rowsWrap);

  var anchor = cfg.rowCommits.length;

  function redrawRows() {
    rowsWrap.innerHTML = '';
    cfg.rowCommits.length = anchor;
    var btns = obj.buttons;
    for (var i = 0; i < btns.length; i++) {
      if (!btns[i] || typeof btns[i] !== 'object') btns[i] = { label: 'Link', to: pageKeys()[0] || S.currentKey || 'home' };
      var rw = mkEl('div', 'brow');
      setAttr(rw, 'data-rowidx', String(i));

      var lab = ceDiv();
      setAttr(lab, 'data-f', 'label');
      lab.className = 'field blabel';
      lab.innerText = String(btns[i].label == null ? '' : btns[i].label);

      var sel = mkEl('select', 'bmode');
      var oP = mkEl('option'); setAttr(oP, 'value', 'page'); oP.textContent = 'to page';
      var oU = mkEl('option'); setAttr(oU, 'value', 'url'); oU.textContent = 'to URL';
      sel.appendChild(oP); sel.appendChild(oU);
      setAttr(sel, 'data-f', 'mode');
      if (typeof btns[i].url === 'string') sel.selectedIndex = 1;

      var toIn = mkEl('input', 'bto');
      setAttr(toIn, 'type', 'text');
      setAttr(toIn, 'list', 'page-options');
      setAttr(toIn, 'data-f', 'to');
      toIn.value = (typeof btns[i].to === 'string') ? btns[i].to : '';

      var urlIn = mkEl('input', 'burl');
      setAttr(urlIn, 'type', 'text');
      setAttr(urlIn, 'data-f', 'url');
      urlIn.value = (typeof btns[i].url === 'string') ? btns[i].url : '';

      var nt = mkEl('input', 'bnt');
      setAttr(nt, 'type', 'checkbox');
      setAttr(nt, 'data-f', 'newtab');
      nt.checked = !!btns[i].newtab;

      var rm = mkEl('button', 'bremove');
      rm.textContent = 'remove';
      rm.addEventListener('click', function () {
        syncFields();
        var at = Number(setAttrGet(rw, 'data-rowidx'));
        if (!isNaN(at) && at >= 0 && at < obj.buttons.length) {
          obj.buttons.splice(at, 1);
          S.dirty = true; markDirty();
          scheduleMainPatch();
        }
        redrawRows();
      });

      rw.appendChild(lab); rw.appendChild(sel); rw.appendChild(toIn);
      rw.appendChild(urlIn); rw.appendChild(nt); rw.appendChild(rm);
      rowsWrap.appendChild(rw);

      var commit = trackMain(function () { commitRowButton(rw, obj); });
      cfg.rowCommits.push(commit);
      watch(lab, commit);
      watch(sel, commit);
      watch(toIn, commit);
      watch(urlIn, commit);
      watch(nt, commit);
    }
  }
  redrawRows();
}

export function commitRowButton(rw, obj) {
  if (!Array.isArray(obj.buttons)) return;
  var i = Number(setAttrGet(rw, 'data-rowidx'));
  if (isNaN(i) || i < 0 || i >= obj.buttons.length) return;
  var b = obj.buttons[i];
  if (!b || typeof b !== 'object') return;
  var label = val(rw.querySelector('[data-f="label"]'));
  var mode = val(rw.querySelector('[data-f="mode"]'));
  if (mode === 'page') {
    var key = val(rw.querySelector('[data-f="to"]')).trim();
    if (pageKeys().indexOf(key) < 0) return;
    if (isButtonShape(b) && b.to === key && String(b.label) === label) return;
    setToFields(b, { label: label, to: key });
  } else if (mode === 'url') {
    var url = val(rw.querySelector('[data-f="url"]')).trim();
    if (url === '') return;
    var nt = rw.querySelector('[data-f="newtab"]');
    if (isButtonShape(b) && b.url === url && String(b.label) === label && !!b.newtab === (nt ? nt.checked : false)) return;
    setToFields(b, { label: label, url: url, newtab: nt ? nt.checked : false });
  }
}

export function createPanel(container, cfg) {
  cfg.rowCommits = [];
  S.PANEL_CFGS.push(cfg);
  container.className = 'panel';
  redrawPanel(cfg);
}

/* links-only panels: the site menu + footer links (one view per array, so
   the menu rows and the override panels never fight over the same list) */
export function redrawLinksPanel(cfg) {
  var c = cfg.container;
  c.innerHTML = '';
  cfg.rowCommits = [];
  var obj = cfg.getObj();

  var head = mkEl('div', 'panel-head');
  var title = mkEl('span', 'panel-title');
  title.textContent = cfg.label;
  head.appendChild(title);

  var addBtn = mkEl('button', 'panel-btn add-btn');
  addBtn.textContent = '+ add link';
  addBtn.addEventListener('click', function () {
    syncFields();
    var o = cfg.getObj();
    if (!o) return;
    if (!Array.isArray(o.buttons)) o.buttons = [];
    var firstKey = pageKeys().length ? pageKeys()[0] : (S.currentKey || 'home');
    o.buttons.push({ label: 'Link', to: firstKey });
    S.dirty = true; markDirty();
    scheduleMainPatch();
    redrawLinksPanel(cfg);
  });
  head.appendChild(addBtn);

  if (cfg.automatic) {
    var autoBtn = mkEl('button', 'panel-btn auto-btn');
    autoBtn.textContent = 'Auto menu from pages';
    autoBtn.addEventListener('click', function () {
      syncFields();
      var o = cfg.getObj();
      if (!o) return;
      var out = [];
      for (var i = 0; i < S.model.pages.length; i++) {
        var p = S.model.pages[i];
        out.push({ label: String(p.title == null ? p.key : p.title), to: String(p.key) });
      }
      o.buttons = out;
      S.dirty = true; markDirty();
      scheduleMainPatch();
      redrawLinksPanel(cfg);
      setStatus('Menu rebuilt', out.length + ' header links generated from the current page order');
    });
    head.appendChild(autoBtn);
  }
  c.appendChild(head);

  var note = mkEl('div', 'panel-note');
  note.textContent = cfg.note || '';
  c.appendChild(note);

  if (!Array.isArray(obj.buttons)) obj.buttons = [];
  var rowsWrap = mkEl('div', 'brows');
  c.appendChild(rowsWrap);

  function redrawRows() {
    rowsWrap.innerHTML = '';
    cfg.rowCommits.length = 0;
    var btns = obj.buttons;
    for (var i = 0; i < btns.length; i++) {
      if (!btns[i] || typeof btns[i] !== 'object') btns[i] = { label: 'Link', to: pageKeys()[0] || S.currentKey || 'home' };
      var rw = mkEl('div', 'brow');
      setAttr(rw, 'data-rowidx', String(i));

      var lab = ceDiv();
      setAttr(lab, 'data-f', 'label');
      lab.className = 'field blabel';
      lab.innerText = String(btns[i].label == null ? '' : btns[i].label);

      var sel = mkEl('select', 'bmode');
      var oP = mkEl('option'); setAttr(oP, 'value', 'page'); oP.textContent = 'to page';
      var oU = mkEl('option'); setAttr(oU, 'value', 'url'); oU.textContent = 'to URL';
      sel.appendChild(oP); sel.appendChild(oU);
      setAttr(sel, 'data-f', 'mode');
      if (typeof btns[i].url === 'string') sel.selectedIndex = 1;

      var toIn = mkEl('input', 'bto');
      setAttr(toIn, 'type', 'text');
      setAttr(toIn, 'list', 'page-options');
      setAttr(toIn, 'data-f', 'to');
      toIn.value = (typeof btns[i].to === 'string') ? btns[i].to : '';

      var urlIn = mkEl('input', 'burl');
      setAttr(urlIn, 'type', 'text');
      setAttr(urlIn, 'data-f', 'url');
      urlIn.value = (typeof btns[i].url === 'string') ? btns[i].url : '';

      var nt = mkEl('input', 'bnt');
      setAttr(nt, 'type', 'checkbox');
      setAttr(nt, 'data-f', 'newtab');
      nt.checked = !!btns[i].newtab;

      var anIn = mkEl('input', 'ban');
      setAttr(anIn, 'type', 'text');
      setAttr(anIn, 'data-f', 'anchor');
      anIn.value = (typeof btns[i].anchor === 'string') ? btns[i].anchor : '';

      var rm = mkEl('button', 'bremove');
      rm.textContent = 'remove';
      rm.addEventListener('click', function () {
        syncFields();
        var at = Number(setAttrGet(rw, 'data-rowidx'));
        if (!isNaN(at) && at >= 0 && obj.buttons.length) {
          obj.buttons.splice(at, 1);
          S.dirty = true; markDirty();
          scheduleMainPatch();
        }
        redrawRows();
      });

      rw.appendChild(lab); rw.appendChild(sel); rw.appendChild(toIn);
      rw.appendChild(urlIn); rw.appendChild(nt); rw.appendChild(anIn); rw.appendChild(rm);
      rowsWrap.appendChild(rw);

      var commit = trackMain(function () { commitRowButton(rw, obj); });
      cfg.rowCommits.push(commit);
      watch(lab, commit);
      watch(sel, commit);
      watch(toIn, commit);
      watch(urlIn, commit);
      watch(nt, commit);

      var commitAnchor = trackMain(function () {
        if (!Array.isArray(obj.buttons)) return;
        var at = Number(setAttrGet(rw, 'data-rowidx'));
        if (isNaN(at) || at < 0 || at >= obj.buttons.length) return;
        var b = obj.buttons[at];
        if (!b || typeof b !== 'object') return;
        var v = val(anIn).trim();
        if (v !== '' && !slugProblem(v)) { b.anchor = v; return; }
        if (v === '' && 'anchor' in b) delete b.anchor;
      });
      cfg.rowCommits.push(commitAnchor);
      watch(anIn, commitAnchor);
    }
  }
  redrawRows();
}

export function createLinksPanel(container, cfg) {
  cfg.rowCommits = [];
  S.PANEL_CFGS.push(cfg);
  container.className = 'panel';
  redrawLinksPanel(cfg);
}

export function renderMenuPanels() {
  if (!MENU_BODY) return;
  MENU_BODY.innerHTML = '';
  if (!S.model) return;

  /* header display text (title / subtitle / logo) — separate from the link rows */
  var hp = mkEl('div', 'panel');
  MENU_BODY.appendChild(hp);
  var hHead = mkEl('div', 'panel-head');
  var hTitle = mkEl('span', 'panel-title');
  hTitle.textContent = 'Site header text';
  hHead.appendChild(hTitle);
  hp.appendChild(hHead);

  var tLab = mkEl('span', 'field-label');
  tLab.textContent = 'site title:';
  var tF = ceDiv();
  tF.innerText = String(S.model.header.title == null ? '' : S.model.header.title);
  var cT = trackMain(function () { S.model.header.title = val(tF); });
  S.panelFields.push(cT);
  watch(tF, cT);
  hp.appendChild(tLab); hp.appendChild(tF);

  var sLab = mkEl('span', 'field-label');
  sLab.textContent = 'subtitle:';
  var sF = ceDiv();
  sF.innerText = String(S.model.header.subtitle == null ? '' : S.model.header.subtitle);
  var cS = trackMain(function () { S.model.header.subtitle = val(sF); });
  S.panelFields.push(cS);
  watch(sF, cS);
  hp.appendChild(sLab); hp.appendChild(sF);

  var lLab = mkEl('span', 'field-label');
  lLab.textContent = 'logo asset (empty = none):';
  var lIn = mkEl('input', 'panel-field logo');
  setAttr(lIn, 'type', 'text');
  setAttr(lIn, 'list', 'asset-options');
  lIn.value = (S.model.header.logo_asset == null) ? '' : String(S.model.header.logo_asset);
  var cL = trackMain(function () {
    var v = val(lIn).trim();
    S.model.header.logo_asset = (v === '') ? null : v;
  });
  S.panelFields.push(cL);
  watch(lIn, cL);
  hp.appendChild(lLab); hp.appendChild(lIn);

  /* header links = the site menu */
  var menuWrap = mkEl('div', 'menu-header');
  MENU_BODY.appendChild(menuWrap);
  createLinksPanel(menuWrap, {
    container: menuWrap, kind: 'links', field: 'header', site: true, automatic: true,
    label: 'Site menu (header links)',
    note: 'The menu shown at the top of every page. "Auto menu from pages" rebuilds it from the current page order; links can also be added or edited one by one.',
    getObj: function () { return S.model.header; }
  });

  /* footer links */
  var footWrap = mkEl('div', 'menu-footer');
  MENU_BODY.appendChild(footWrap);
  createLinksPanel(footWrap, {
    container: footWrap, kind: 'links', field: 'footer', site: true,
    label: 'Footer links',
    note: 'Links shown at the bottom of every page.',
    getObj: function () { return S.model.footer; }
  });

  /* footer text */
  var ftWrap = mkEl('div', 'panel');
  MENU_BODY.appendChild(ftWrap);
  var ftHead = mkEl('div', 'panel-head');
  var ftTitle = mkEl('span', 'panel-title');
  ftTitle.textContent = 'Footer text';
  ftHead.appendChild(ftTitle);
  ftWrap.appendChild(ftHead);
  var xLab = mkEl('span', 'field-label');
  xLab.textContent = 'footer text:';
  var xF = ceDiv();
  xF.innerText = String(S.model.footer.text == null ? '' : S.model.footer.text);
  var cX = trackMain(function () { S.model.footer.text = val(xF); });
  S.panelFields.push(cX);
  watch(xF, cX);
  ftWrap.appendChild(xLab); ftWrap.appendChild(xF);
}