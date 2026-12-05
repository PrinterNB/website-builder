import { mkEl, setAttrGet } from './dom.js';
import { csrfToken } from './api.js';
import { S, markDirty, syncFields } from './state.js';
import { renderCards } from './cards.js';
import { refreshAssetOptions } from './pages.js';
import { commit, scheduleBlockPatch } from '../canvas/controller.js';

/* ---------- 10. upload ---------- */

export async function uploadFromFile(card) {
  var inp = card.uploadBox;
  if (!inp) return;
  var f = inp.value;
  if (!(f instanceof File)) {
    card.note.textContent = 'Upload failed: the file control did not hand over a file (drag a file onto the dashed box, or browse for one).';
    S.pendingNotes[card.idx] = card.note.textContent;
    return;
  }
  card.note.textContent = 'Uploading "' + f.name + '" to POST /api/upload …';
  try {
    var r = await fetch('/api/upload?name=' + encodeURIComponent(f.name), {
      method: 'POST',
      headers: { 'X-WXB-Token': csrfToken() },
      body: f
    });
    if (r.status === 200) {
      var ct = (r.headers.get('content-type') || '').toLowerCase();
      if (ct.indexOf('application/json') === -1) throw new Error('upload answered non-JSON');
      var j = await r.json();
      if (!j || j.ok !== true) throw new Error('upload answered ok !== true');
      var asset = (j.asset && String(j.asset)) || f.name;
      if (S.model && S.model.assets && typeof S.model.assets === 'object') {
        S.model.assets[asset] = { uploaded: new Date().toISOString(), bytes: f.size };
      }
      syncFields();
      var bprops = (card.block && card.block.props && typeof card.block.props === 'object')
        ? card.block.props
        : (card.block && typeof card.block === 'object' ? (card.block.props = {}) : null);
      if (card.uploadTarget === 'assets') {
        if (bprops) {
          commit('upload', function () {
            if (!Array.isArray(bprops.assets)) bprops.assets = [];
            var haveIt = false;
            for (var ai = 0; ai < bprops.assets.length; ai++) {
              if (String(bprops.assets[ai]) === asset) haveIt = true;
            }
            if (!haveIt) bprops.assets.push(asset);
          });
        }
      } else if (bprops) {
        commit('upload', function () { bprops.asset = asset; });
      }
      /* the frame shows the new image within the same 120 ms window */
      if (card.block && typeof card.block.id === 'string') scheduleBlockPatch(card.block.id);
      S.uploadedNames[asset] = true;
      S.uploadedNames[f.name] = true;
      S.dirty = true; markDirty();
      var idx = Number(setAttrGet(inp, 'data-idx'));
      S.pendingNotes[idx] = 'Uploaded → asset "' + asset + '" (now set on this card).';
      S.selectedIdx = card.idx;
      if (card.block && typeof card.block.id === 'string') S.selectedId = card.block.id;
      refreshAssetOptions();
      renderCards();
    } else if (r.status === 400) {
      var bad = null;
      try {
        if ((r.headers.get('content-type') || '').indexOf('application/json') !== -1) bad = await r.json();
      } catch (e2) {}
      var msg = (bad && bad.error) ? String(bad.error) : 'server rejected the upload';
      card.note.innerHTML = '';
      var errSpan = mkEl('span', 'err');
      errSpan.textContent = 'Upload failed: ' + msg;
      card.note.appendChild(errSpan);
      S.pendingNotes[card.idx] = card.note.textContent;
    } else {
      S.pendingNotes[card.idx] = 'Upload failed: unexpected HTTP ' + r.status;
      renderCards();
    }
  } catch (err) {
    S.pendingNotes[card.idx] = 'Upload failed: ' + String(err);
    renderCards();
  }
}