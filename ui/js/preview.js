import { setAttr, FRAME } from './dom.js';
import { S } from './state.js';

/* ---------- 9. preview ---------- */

export function refreshPreview() {
  if (!FRAME || !S.model || S.currentKey == null) return;
  var url = '/preview/' + encodeURIComponent(String(S.currentKey)) + '.html?v=' + String(S.saveV);
  setAttr(FRAME, 'src', url);
}