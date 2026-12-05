import { FRAME } from './dom.js';
import { S } from './state.js';
import { loadPage } from '../canvas/bridge.js';

/* ---------- 9. preview ---------- */

/* A full frame load. Normal editing patches the frame in place (wb:patch-*);
   this is only for what genuinely needs a fresh document: boot, a page switch,
   a renamed key, a reset. */
export function refreshPreview() {
  if (!FRAME || !S.model || S.currentKey == null) return;
  loadPage(S.currentKey);
}