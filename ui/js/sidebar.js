import { setAttr, setStatus, FRAME_WRAP, DEVICE_READ, SIDEBAR } from './dom.js';
import { S } from './state.js';
import { renderChips, renderPresets } from './add.js';
import { renderPagesSection, renderPageOps, refreshPageOptions, refreshAssetOptions } from './pages.js';
import { renderMenuPanels } from './menus.js';
import { renderSettings } from './design.js';
import { renderDesigns } from './designs.js';

/* ---------- 8. sidebar chrome: groups, collapse, device widths ---------- */

export function renderSidebar() {
  S.panelFields = [];
  S.PANEL_CFGS = [];
  S.pendingNotes = {};
  renderChips();
  renderPresets();
  renderPagesSection();
  renderPageOps();
  renderMenuPanels();
  renderSettings();
  renderDesigns();
  refreshPageOptions();
  refreshAssetOptions();
}

export function setFrameDevice(dev) {
  var want = (dev === 'tablet' || dev === 'phone') ? dev : 'desktop';
  S.currentDevice = want;
  if (FRAME_WRAP) setAttr(FRAME_WRAP, 'data-device', want);
  if (DEVICE_READ) {
    DEVICE_READ.textContent = want + ' · ' + (want === 'desktop' ? 'full width' : (want === 'tablet' ? '768 px' : '390 px'));
  }
  var dbs = document.querySelectorAll('.device-btn');
  for (var i = 0; i < dbs.length; i++) {
    if (dbs[i].getAttribute('data-device') === want) setAttr(dbs[i], 'data-active', '1');
    else dbs[i].removeAttribute('data-active');
  }
}

export function bindSidebarControls() {
  var cb = document.querySelector('#collapse-btn');
  if (cb) {
    cb.addEventListener('click', function () {
      if (!SIDEBAR) return;
      var open = (SIDEBAR.getAttribute('data-open') || '1') === '1';
      setAttr(SIDEBAR, 'data-open', open ? '0' : '1');
      setAttr(cb, 'aria-expanded', open ? 'false' : 'true');
      setStatus(open ? 'Presentation mode' : 'Panel open',
        open ? 'sidebar collapsed — the preview fills the window (click the chevron tab to bring the panel back)'
             : 'editor panel is back (360 px)');
    });
  }

  var toggles = document.querySelectorAll('.group-toggle');
  for (var i = 0; i < toggles.length; i++) {
    (function (btn) {
      btn.addEventListener('click', function () {
        var hostId = btn.getAttribute('data-group');
        if (!hostId) return;
        var host = document.getElementById(hostId);
        if (!host) return;
        var open = (host.getAttribute('data-open') || '1') === '1';
        setAttr(host, 'data-open', open ? '0' : '1');
      });
    })(toggles[i]);
  }

  var dbs = document.querySelectorAll('.device-btn');
  for (var d = 0; d < dbs.length; d++) {
    (function (btn) {
      btn.addEventListener('click', function () {
        var dev = btn.getAttribute('data-device');
        if (dev === S.currentDevice) return;
        setFrameDevice(dev);
        setStatus('Preview width', dev + ' (' + (dev === 'tablet' ? '768 px' : dev === 'phone' ? '390 px' : 'full window') + ') — the page reflows, the model did not change');
      });
    })(dbs[d]);
  }
}