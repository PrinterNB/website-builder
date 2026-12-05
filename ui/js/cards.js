import { paintCards } from '../canvas/controller.js';
import { renderLayers } from '../panels/layers.js';
import { syncInspectorView } from '../panels/inspector.js';

/* ---------- 3. page-structure views (formerly the block cards) ---------- */

/* The card editor is gone: #b-structure now hosts the layers list (the page's
   block tree) with the schema-driven inspector underneath it. renderCards()
   keeps its name and call sites -- the controller, the page ops and the
   chrome all funnel through it -- and rebuilds both views:

     renderLayers()      the indented tree, refilling S.liveCards with rows
     paintCards()        moves the .selected class (no rebuild, no focus loss)
     syncInspectorView() full rebuild when the selection moved, an in-place
                         value refresh otherwise (canvas inline edits) */
export function renderCards() {
  renderLayers();
  paintCards();
  syncInspectorView();
}