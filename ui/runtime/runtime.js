/* editor canvas runtime -- runs INSIDE the preview iframe, edit mode only.
   Classic script (the frame has an opaque origin; module scripts would be
   CORS-fetched and fail). Zero imports. All canvas geometry lives here
   because this is the only party with reliable coordinates.

   Protocol: every message is {v:1, t:"wb:*", ...}; both sides verify
   event.source and the sid nonce from the wb:hello handshake. The parent
   (editor chrome) never touches this document's DOM directly. */
(function () {
  'use strict';
  if (window.__wbRuntime) return;
  window.__wbRuntime = true;

  var sid = null;              // handshake nonce, set by wb:hello
  var selectedId = null;
  var hoverId = null;
  var inline = null;           // {id, field, el, originalHtml} while editing

  /* block type -> [css selector within the wrapper, prop key] for inline text */
  var INLINE_TABLE = {
    heading: ['h1, h2, h3', 'text'],
    paragraph: ['p', 'text'],
    quote: ['blockquote p', 'text'],
    strip: ['.strip', 'text'],
    box: ['.box-title', 'title']
  };

  function send(t, payload) {
    var msg = payload || {};
    msg.v = 1;
    msg.t = t;
    if (sid) msg.sid = sid;
    try { window.parent.postMessage(msg, '*'); } catch (e) { /* parent gone */ }
  }

  function wbOf(el) {
    while (el && el !== document) {
      if (el.nodeType === 1 && el.hasAttribute && el.hasAttribute('data-wb')) return el;
      el = el.parentNode;
    }
    return null;
  }

  function nodeById(id) {
    if (!id) return null;
    try { return document.querySelector('[data-wb="' + CSS.escape(String(id)) + '"]'); }
    catch (e) { return null; }
  }

  /* ---------- geometry helpers ---------- */

  function topLevelWraps() {
    var main = document.querySelector('main.content');
    if (!main) return [];
    var out = [];
    for (var i = 0; i < main.children.length; i++) {
      var c = main.children[i];
      if (c.nodeType === 1 && c.hasAttribute('data-wb')) out.push(c);
    }
    return out;
  }

  function clearInsertMarks() {
    var marked = document.querySelectorAll('.wb-insert-before, .wb-insert-after');
    for (var i = 0; i < marked.length; i++) {
      marked[i].classList.remove('wb-insert-before');
      marked[i].classList.remove('wb-insert-after');
    }
  }

  /* insertion point for a drag at (clientX, clientY): {before, index} where
     index is the position among main.content's top-level wrappers */
  function computeInsertionPoint(x, y) {
    var wraps = topLevelWraps();
    if (!wraps.length) return { before: null, index: 0 };
    for (var i = 0; i < wraps.length; i++) {
      var r = wraps[i].getBoundingClientRect();
      if (y < r.top) return { before: wraps[i], index: i };
      if (y > r.bottom) continue;
      /* inside this wrap's band: upper half -> before it, lower half -> after */
      return (y < r.top + r.height / 2) ? { before: wraps[i], index: i }
                                        : { before: wraps[i], index: i + 1 };
    }
    return { before: null, index: wraps.length };
  }

  function showInsertMark(ip) {
    clearInsertMarks();
    var wraps = topLevelWraps();
    if (!wraps.length) return;
    if (ip.index < wraps.length) wraps[ip.index].classList.add('wb-insert-before');
    else if (ip.index > 0) wraps[ip.index - 1].classList.add('wb-insert-after');
  }

  /* ---------- hover / select / links ---------- */

  document.addEventListener('pointerover', function (e) {
    var w = wbOf(e.target);
    var id = w ? w.getAttribute('data-wb') : null;
    if (id === hoverId) return;
    var prev = hoverId ? nodeById(hoverId) : null;
    if (prev) prev.classList.remove('wb-hover');
    hoverId = id;
    if (w) w.classList.add('wb-hover');
    send('wb:hover', { id: id });
  }, true);

  document.addEventListener('click', function (e) {
    if (inline && e.target.isContentEditable) return;  // let text selection work
    var a = e.target.closest ? e.target.closest('a') : null;
    if (a) {
      var href = a.getAttribute('href') || '';
      /* internal preview links: the parent switches pages instead of the
         iframe navigating away (keeps currentKey in sync) */
      if (/^(\/preview\/|[A-Za-z0-9._-]+\.html|index\.html)/.test(href) && !/^https?:\/\//i.test(href)) {
        e.preventDefault();
        e.stopPropagation();
        send('wb:link', { href: href });
        return;
      }
    }
    var w = wbOf(e.target);
    if (!w) { send('wb:select', { ids: [], cause: 'canvas-empty' }); return; }
    var id = w.getAttribute('data-wb');
    selectedId = id;
    var sel = document.querySelectorAll('.wb-selected');
    for (var i = 0; i < sel.length; i++) sel[i].classList.remove('wb-selected');
    w.classList.add('wb-selected');
    send('wb:select', { ids: [id], cause: 'click' });
    measure(id);
  }, true);

  /* ---------- key forwarding (focus lives in the frame; the parent's own
     keydown listener never fires for keys pressed here) ---------- */

  var HANDLED = {};
  ['Backspace', 'Delete', 'Escape'].forEach(function (k) { HANDLED[k] = 1; });

  document.addEventListener('keydown', function (e) {
    if (inline) {
      if (e.key === 'Escape') { e.preventDefault(); cancelInline(); }
      else if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); commitInline(); }
      return; /* every other key belongs to the contenteditable */
    }
    var mod = e.metaKey || e.ctrlKey;
    var known = HANDLED[e.key] ||
      (mod && ['z', 'Z', 'd', 'D', 'c', 'C', 'v', 'V', 'x', 'X'].indexOf(e.key) >= 0);
    if (!known) return;
    e.preventDefault();
    send('wb:key', { key: e.key, meta: !!e.metaKey, ctrl: !!e.ctrlKey,
                     shift: !!e.shiftKey, alt: !!e.altKey });
    if (e.key === 'Escape') {
      selectedId = null;
      var sel = document.querySelectorAll('.wb-selected');
      for (var i = 0; i < sel.length; i++) sel[i].classList.remove('wb-selected');
      send('wb:select', { ids: [], cause: 'escape' });
    }
  }, true);

  /* ---------- scroll + resize reporting ---------- */

  var scrollQueued = false;
  window.addEventListener('scroll', function () {
    if (scrollQueued) return;
    scrollQueued = true;
    requestAnimationFrame(function () {
      scrollQueued = false;
      send('wb:scroll', { y: Math.round(window.scrollY || window.pageYOffset || 0) });
      measure(selectedId || hoverId);
    });
  }, { passive: true });

  window.addEventListener('resize', function () {
    measure(selectedId || hoverId);
  });

  function measure(id) {
    var el = nodeById(id);
    if (!el) return;
    var r = el.getBoundingClientRect();
    send('wb:measure', { id: id, rect: { x: r.left, y: r.top, w: r.width, h: r.height } });
  }

  /* ---------- drag to add (chips/presets from the parent panel) ---------- */

  var dragPreviewKey = null;
  var dragActive = false;     // one wb:drag-enter per drag session

  function setWrappersDraggable(on) {
    var ws = document.querySelectorAll('[data-wb]');
    for (var i = 0; i < ws.length; i++) {
      if (on) ws[i].setAttribute('draggable', 'true');
      else ws[i].removeAttribute('draggable');
    }
  }

  /* dragging an EXISTING block to reorder it (as opposed to a chip/preset
     dragged in from the parent panel) */
  document.addEventListener('dragstart', function (e) {
    if (inline || !e.dataTransfer) return;
    var w = wbOf(e.target);
    if (!w) return;
    e.dataTransfer.setData('application/x-wxb-move', w.getAttribute('data-wb'));
    e.dataTransfer.effectAllowed = 'move';
  }, true);

  document.addEventListener('dragover', function (e) {
    var types = e.dataTransfer ? Array.prototype.slice.call(e.dataTransfer.types || []) : [];
    var isOurs = types.indexOf('application/x-wxb-block') >= 0 ||
                 types.indexOf('application/x-wxb-preset') >= 0 ||
                 types.indexOf('application/x-wxb-move') >= 0;
    if (!isOurs) return;
    e.preventDefault();
    if (e.dataTransfer) {
      var mtypes = Array.prototype.slice.call(e.dataTransfer.types || []);
      e.dataTransfer.dropEffect = mtypes.indexOf('application/x-wxb-move') >= 0 ? 'move' : 'copy';
    }
    if (!dragActive) {
      /* first sight of our drag: light up the drop target (the ONLY feedback
         on an empty canvas -- no blocks means no insertion mark) and tell the
         parent, which shows it in the status bar */
      dragActive = true;
      document.body.classList.add('wb-drag-over');
      send('wb:drag-enter', {});
    }
    var ip = computeInsertionPoint(e.clientX, e.clientY);
    showInsertMark(ip);
    var key = ip.index + ':' + (ip.before ? ip.before.getAttribute('data-wb') : '');
    if (key !== dragPreviewKey) {
      dragPreviewKey = key;
      send('wb:drop-preview', { parentId: '__root__', index: ip.index });
    }
  });

  function endDragHint() {
    dragActive = false;
    document.body.classList.remove('wb-drag-over');
  }

  document.addEventListener('dragleave', function (e) {
    if (!e.relatedTarget) { clearInsertMarks(); dragPreviewKey = null; endDragHint(); }
  });

  document.addEventListener('drop', function (e) {
    var dt = e.dataTransfer;
    if (!dt) return;
    var type = dt.getData('application/x-wxb-block');
    var presetId = dt.getData('application/x-wxb-preset');
    var moveId = dt.getData('application/x-wxb-move');
    if (!type && !presetId && !moveId) return;
    e.preventDefault();
    clearInsertMarks();
    dragPreviewKey = null;
    endDragHint();
    var ip = computeInsertionPoint(e.clientX, e.clientY);
    var msg = { parentId: '__root__', index: ip.index };
    if (moveId) msg.moveId = moveId;
    else if (type) msg.type = type;
    else msg.presetId = Number(presetId);
    send('wb:drop', msg);
  });

  /* ---------- inline text editing ---------- */

  function htmlToMdLite(html) {
    var tpl = document.createElement('template');
    tpl.innerHTML = html;
    function walk(node) {
      var out = '';
      for (var i = 0; i < node.childNodes.length; i++) {
        var c = node.childNodes[i];
        if (c.nodeType === 3) { out += c.nodeValue; continue; }
        if (c.nodeType !== 1) continue;
        var tag = c.tagName;
        if (tag === 'BR') { out += '\n'; continue; }
        if (tag === 'STRONG' || tag === 'B') { out += '**' + walk(c) + '**'; continue; }
        if (tag === 'EM' || tag === 'I') { out += '*' + walk(c) + '*'; continue; }
        if (tag === 'A') {
          var href = c.getAttribute('href') || '';
          var m = href.match(/^\/preview\/([a-z0-9-]+)\.html/);
          if (m) { out += '[' + walk(c) + '](to:' + m[1] + ')'; continue; }
          if (/^https?:\/\//i.test(href)) { out += '[' + walk(c) + '](' + href + ')'; continue; }
          out += walk(c); /* same-page anchors etc: keep the text */
          continue;
        }
        out += walk(c); /* everything else flattens to text */
      }
      return out;
    }
    return walk(tpl.content).replace(/[ \t]+\n/g, '\n').replace(/^\n+|\n+$/g, '');
  }

  function startInline(id, field) {
    cancelInline();
    var w = nodeById(id);
    if (!w) return false;
    var type = w.getAttribute('data-wb-type');
    var entry = INLINE_TABLE[type];
    var selector = entry ? entry[0] : null;
    var prop = field || (entry ? entry[1] : null);
    var el = selector ? w.querySelector(selector) : null;
    if (!el || !prop) return false;
    inline = { id: id, field: prop, el: el, originalHtml: el.innerHTML };
    setWrappersDraggable(false);
    el.setAttribute('contenteditable', 'true');
    el.setAttribute('spellcheck', 'false');
    el.setAttribute('data-wb-field', prop);
    el.focus();
    /* caret to the end */
    var range = document.createRange();
    range.selectNodeContents(el);
    range.collapse(false);
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    el.addEventListener('blur', onInlineBlur);
    return true;
  }

  function onInlineBlur() { commitInline(); }

  function commitInline() {
    if (!inline) return;
    var cur = inline;
    inline = null;
    cur.el.removeEventListener('blur', onInlineBlur);
    cur.el.removeAttribute('contenteditable');
    cur.el.removeAttribute('data-wb-field');
    setWrappersDraggable(true);
    var value = htmlToMdLite(cur.el.innerHTML);
    send('wb:commit', { id: cur.id, field: cur.field, value: value });
  }

  function cancelInline() {
    if (!inline) return;
    var cur = inline;
    inline = null;
    cur.el.removeEventListener('blur', onInlineBlur);
    cur.el.removeAttribute('contenteditable');
    cur.el.removeAttribute('data-wb-field');
    cur.el.innerHTML = cur.originalHtml;
    setWrappersDraggable(true);
  }

  /* ---------- patch application ---------- */

  function swapElement(selector, html) {
    if (typeof html !== 'string' || html === '') return;
    var el = document.querySelector(selector);
    if (!el) return;
    var tpl = document.createElement('template');
    tpl.innerHTML = html;
    el.replaceWith(tpl.content.firstChild);
  }

  function applyPatchMain(html, css, header, footer) {
    var main = document.querySelector('main.content');
    if (!main) return;
    swapElement('header.site-header', header);
    swapElement('footer.site-footer', footer);
    /* scroll preservation: keep the selected block under the user's eye */
    var selEl = selectedId ? nodeById(selectedId) : null;
    var beforeTop = selEl ? selEl.getBoundingClientRect().top : null;
    main.innerHTML = html;
    var styleEl = document.getElementById('wb-custom-css');
    if (!styleEl) {
      styleEl = document.createElement('style');
      styleEl.id = 'wb-custom-css';
      document.head.appendChild(styleEl);
    }
    styleEl.textContent = css || '';
    /* the fresh main.innerHTML has no draggable attributes -- re-arm, or
       every block becomes un-draggable after the first insert/move */
    if (!inline) setWrappersDraggable(true);
    if (selEl == null && beforeTop == null) { measure(selectedId); return; }
    var afterEl = selectedId ? nodeById(selectedId) : null;
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        if (afterEl) {
          var delta = afterEl.getBoundingClientRect().top - beforeTop;
          if (delta) window.scrollBy(0, delta);
        }
        measure(selectedId);
      });
    });
  }

  /* ---------- the parent -> runtime message switch ---------- */

  window.addEventListener('message', function (e) {
    var msg = e.data;
    if (!msg || typeof msg !== 'object' || typeof msg.t !== 'string') return;
    if (msg.t.indexOf('wb:') !== 0) return;
    if (sid && msg.sid && msg.sid !== sid) return;   /* stale handshake */

    switch (msg.t) {
      case 'wb:hello':
        sid = msg.sid || sid;
        setWrappersDraggable(true);
        if (Array.isArray(msg.selection) && msg.selection.length) {
          applySelect(msg.selection);
        }
        if (typeof msg.scrollY === 'number' && msg.scrollY > 0 &&
            Math.abs((window.scrollY || 0) - msg.scrollY) > 4) {
          window.scrollTo(0, msg.scrollY);
        }
        if (msg.editMode === false) document.body.classList.add('wb-present');
        else document.body.classList.remove('wb-present');
        break;
      case 'wb:select':
        applySelect(msg.ids || []);
        break;
      case 'wb:hover':
        var hw = msg.id ? nodeById(msg.id) : null;
        var prevH = hoverId ? nodeById(hoverId) : null;
        if (prevH) prevH.classList.remove('wb-hover');
        hoverId = msg.id || null;
        if (hw) hw.classList.add('wb-hover');
        break;
      case 'wb:patch-block':
      case 'wb:patch-nodes': {
        var nodes = msg.t === 'wb:patch-block'
          ? [{ id: msg.id, html: msg.html }]
          : (msg.nodes || []);
        var missing = false;
        for (var i = 0; i < nodes.length; i++) {
          var el = nodeById(nodes[i].id);
          if (!el) { missing = true; continue; }
          el.outerHTML = nodes[i].html;
        }
        if (missing) send('wb:need-main', {});  /* structure drifted: full re-patch */
        /* replaced wrappers come from the server WITHOUT draggable -- re-arm
           or reorder-drag dies after the first patch */
        if (!inline) setWrappersDraggable(true);
        measure(selectedId);
        break;
      }
      case 'wb:patch-main':
        applyPatchMain(msg.html || '', msg.css, msg.header, msg.footer);
        break;
      case 'wb:patch-theme': {
        var link = document.querySelector('link[rel="stylesheet"]:not([href="editor.css"])');
        if (link) {
          var base = (link.getAttribute('href') || 'style.css').split('?')[0];
          link.setAttribute('href', base + '?v=' + Date.now());
        }
        break;
      }
      case 'wb:inline':
        if (msg.on) startInline(msg.id, msg.field);
        else cancelInline();
        break;
      case 'wb:anchor': {
        var target = document.getElementById(msg.name);
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
        break;
      }
      case 'wb:edit-mode':
        if (msg.on) document.body.classList.remove('wb-present');
        else document.body.classList.add('wb-present');
        break;
      case 'wb:ping':
        send('wb:pong', { n: msg.n });
        break;
      default:
        break;
    }
  });

  function applySelect(ids) {
    var sel = document.querySelectorAll('.wb-selected');
    for (var i = 0; i < sel.length; i++) sel[i].classList.remove('wb-selected');
    selectedId = (ids && ids.length) ? ids[0] : null;
    if (selectedId) {
      var el = nodeById(selectedId);
      if (el) { el.classList.add('wb-selected'); measure(selectedId); }
    }
  }

  /* ---------- handshake ---------- */

  function postReady() {
    send('wb:ready', {
      docHeight: document.documentElement.scrollHeight,
      scrollY: Math.round(window.scrollY || window.pageYOffset || 0)
    });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', postReady);
  } else {
    postReady();
  }
  /* late hello (frame loaded before the parent finished booting) */
  setTimeout(postReady, 300);
})();