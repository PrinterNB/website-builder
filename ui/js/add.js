import { mkEl, setAttr, setAttrGet, deepCopy, setStatus, blockName, SEC_BODY, ADD_BODY } from './dom.js';
import { iconNode, blockIcon, ICONS } from './icons.js';
import { S, currentPage, pageKeys, syncFields, firstAsset, firstAssetNames, newBlockId } from './state.js';
import { typeGroups, schemaPresets, defaultPropsForType, isContainerType } from './schema.js';
import { renderCards } from './cards.js';
import { commit, insertBlockAt, insertPresetAt } from '../canvas/controller.js';

/* ---------- 4. add elements (chips) + add sections (presets) ---------- */

/* Fallback chip rows for a schema-less boot; the schema's `group`s win when
   /api/schema has loaded. */
export var ELEMENT_ROWS = [
  ['Text', [['heading', 'Heading'], ['paragraph', 'Paragraph']]],
  ['Image', [['image', 'Image']]],
  ['Button', [['button', 'Button'], ['image_button', 'Photo button']]],
  ['Strip', [['strip', 'Strip']]],
  ['Decorative', [['divider', 'Divider'], ['quote', 'Quote'], ['box', 'Box']]],
  ['Gallery', [['gallery', 'Gallery']]],
  ['Video & Music', [['video', 'Video']]],
  ['Interactive', [['list', 'List'], ['anchor', 'Anchor']]],
  ['Embed Code', [['custom_html', 'Custom HTML/CSS']]],
  ['Social', [['social_links', 'Social links']]],
  ['Contact & Forms', [['contact_card', 'Contact card']]]
];

/* Types that may not sit at the page root (server placement rules); the
   controller refuses them on insert too. */
var ROOT_BANNED = ['column'];

export function renderChips() {
  if (!ADD_BODY) return;
  ADD_BODY.innerHTML = '';
  var groups = typeGroups();
  if (groups) {
    for (var gi = 0; gi < groups.length; gi++) {
      var row = mkEl('div', 'chip-row');
      row.appendChild(mkEl('span', 'chip-row-label', groups[gi].group));
      var ts = groups[gi].types;
      for (var ti = 0; ti < ts.length; ti++) {
        if (ROOT_BANNED.indexOf(ts[ti].type) >= 0) continue;
        row.appendChild(chipFor(ts[ti].type, ts[ti].label));
      }
      ADD_BODY.appendChild(row);
    }
    return;
  }
  for (var r = 0; r < ELEMENT_ROWS.length; r++) {
    var rowDef = ELEMENT_ROWS[r];
    var frow = mkEl('div', 'chip-row');
    var lab = mkEl('span', 'chip-row-label');
    lab.textContent = rowDef[0];
    frow.appendChild(lab);
    var chips = rowDef[1];
    for (var ci = 0; ci < chips.length; ci++) {
      frow.appendChild(chipFor(chips[ci][0], chips[ci][1]));
    }
    ADD_BODY.appendChild(frow);
  }
}

function chipFor(type, label) {
  var btn = mkEl('button', 'chip' + (type === 'custom_html' ? ' raw' : ''));
  setAttr(btn, 'data-block', type);
  /* blockIcon: the schema's icon key when it exists in ICONS, else the type
     name, else a neutral glyph -- never an empty svg */
  btn.appendChild(blockIcon(type));
  var tl = mkEl('span', 'tl');
  tl.textContent = String(label || type);
  btn.appendChild(tl);
  if (type === 'custom_html') {
    var rawTag = mkEl('span', 'tl');
    rawTag.textContent = 'raw';
    btn.appendChild(rawTag);
  }
  bindChipClick(btn);
  bindChipDrag(btn, type);
  return btn;
}
export function bindChipClick(btnNode) {
  btnNode.addEventListener('click', function (ev) {
    appendBlock(btnNode.getAttribute('data-block'));
  });
}

/* Drag a chip onto the canvas: the runtime reads application/x-wxb-block on
   drop and reports it back as a wb:drop message. */
export function bindChipDrag(btnNode, type) {
  setAttr(btnNode, 'draggable', 'true');
  btnNode.addEventListener('dragstart', function (ev) {
    if (!ev.dataTransfer) return;
    try {
      ev.dataTransfer.setData('application/x-wxb-block', String(type));
      ev.dataTransfer.effectAllowed = 'copy';
    } catch (e) { /* older datalist semantics: the click path still works */ }
  });
}

/* A fresh node for a chip drop / click / inspector "+ add child". With the
   schema loaded the props come from the schema's field defaults (sentinels
   resolved); the asset/link-aware overrides below fill the slots the schema
   leaves null. Without a schema the hand-written chain applies. */
export function makeDefaultBlock(type) {
  var firstKey = pageKeys().length ? pageKeys()[0] : (S.currentKey || 'home');
  var schemaProps = defaultPropsForType(type);
  if (schemaProps) {
    var props = schemaProps;
    if ((type === 'image' || type === 'image_button') && (props.asset == null || props.asset === '')) {
      props.asset = firstAsset();
    }
    if ((type === 'button' || type === 'image_button') && props.to == null && props.url == null) {
      props.to = firstKey;
    }
    if (type === 'gallery' && !Array.isArray(props.assets)) {
      props.assets = firstAssetNames(3);
    }
    var node = { id: newBlockId(), type: type, props: props };
    if (isContainerType(type)) node.children = [];
    return node;
  }
  if (type === 'heading') props = { text: 'New heading', level: 1 };
  else if (type === 'paragraph') props = { text: 'New paragraph. Supports **bold**, *italic*, [a link](to:' + firstKey + ') and [ext](https://example.com).' };
  else if (type === 'image') props = { asset: firstAsset(), alt: '', width: 'medium', align: 'center', caption: '' };
  else if (type === 'button') props = { label: 'Open', style: 'pill', to: firstKey };
  else if (type === 'image_button') props = { asset: firstAsset(), alt: '', label: 'Open', width: 'medium', shape: 'rounded', to: firstKey };
  else if (type === 'divider') props = {};
  else if (type === 'quote') props = { text: 'A thought worth quoting.', attribution: 'Someone' };
  else if (type === 'contact_card') props = { lines: [{ label: 'Email', value: 'me@example.com', url: '' }] };
  else if (type === 'social_links') props = { items: [{ network: 'Mastodon', url: 'https://', label: 'Mastodon' }] };
  else if (type === 'custom_html') props = { html: '<div class="custom-note">\n  <p>Replace this with your own markup.</p>\n</div>', css: '.custom-note {\n  padding: 12px;\n}' };
  else if (type === 'strip') props = { bg: '#e9ede9', text: 'New strip — click here', align: 'center', height: 'medium' };
  else if (type === 'gallery') props = { assets: firstAssetNames(3), columns: 3, caption: '' };
  else if (type === 'box') props = { variant: 'outline', title: 'Note', lines: ['First line', 'Second line'] };
  else if (type === 'list') props = { ordered: false, items: ['First', 'Second', 'Third'] };
  else if (type === 'video') props = { url: 'https://www.youtube.com/watch?v=REPLACE_ME', title: 'Video' };
  else if (type === 'anchor') props = { name: 'section' };
  else props = {};
  return { id: newBlockId(), type: type, props: props };
}

export function insertBlocks(blocksArr, label, at) {
  var pg = currentPage();
  if (!pg) return 0;
  syncFields();
  if (!Array.isArray(pg.blocks)) pg.blocks = [];
  var made = deepCopy(blocksArr);
  if (!made || !made.length) return 0;
  var pos = at;
  if (pos == null) {
    pos = (S.selectedIdx != null && S.selectedIdx >= 0 && S.selectedIdx < pg.blocks.length)
      ? S.selectedIdx + 1 : pg.blocks.length;
  }
  var lastId = null;
  var ok = commit(label || 'insert', function () {
    for (var i = 0; i < made.length; i++) {
      /* every inserted copy is a NEW block: fresh id, guaranteed props view */
      var node = made[i];
      if (node && typeof node === 'object') {
        node.id = newBlockId();
        if (!node.props || typeof node.props !== 'object') node.props = {};
        lastId = node.id;
      }
      pg.blocks.splice(pos + i, 0, node);
    }
    S.selectedIdx = pos + made.length - 1;
  }, { patch: 'main' });
  if (!ok) return 0;
  S.selectedId = lastId;
  renderCards();
  var where = (pos === 0) ? 'at the top of page "' + S.currentKey + '"'
    : 'after "' + blockName(pg.blocks[pos - 1]) + '" on page "' + S.currentKey + '"';
  setStatus(label, made.length + ' block(s) inserted ' + where);
  return made.length;
}

/* Chip click: append through the controller so the insert is undoable, the
   canvas highlight follows and the inspector picks the new block up. */
export function appendBlock(type) {
  var pg = currentPage();
  if (!pg) return;
  syncFields();
  if (!insertBlockAt(type, pg.blocks.length)) {
    setStatus('Add refused', 'could not add a ' + type + ' block');
  }
}

export function fillPresetAssets(blocksArr) {
  if (!blocksArr) return;
  for (var i = 0; i < blocksArr.length; i++) {
    var b = blocksArr[i];
    if (!b || typeof b !== 'object') continue;
    var pr = (b.props && typeof b.props === 'object') ? b.props : (b.props = {});
    if ((b.type === 'image' || b.type === 'image_button') && (pr.asset == null || pr.asset === '')) {
      pr.asset = firstAsset();
    }
    if (b.type === 'gallery' && (!Array.isArray(pr.assets) || pr.assets.length === 0)) {
      pr.assets = firstAssetNames(3);
    }
  }
}

export var PRESETS = [
  { name: 'Welcome', icon: 'welcome', blurb: 'heading + intro + button',
    blocks: [{ type: 'heading', props: { text: 'Welcome', level: 1 } },
             { type: 'paragraph', props: { text: 'A short intro paragraph. Supports **bold** and *italic*.' } },
             { type: 'button', props: { label: 'Get started', style: 'pill', to: 'home' } }] },
  { name: 'About Me', icon: 'about', blurb: 'heading + paragraph + image',
    blocks: [{ type: 'heading', props: { text: 'About me', level: 2 } },
             { type: 'paragraph', props: { text: 'Who I am and what I make.' } },
             { type: 'image', props: { asset: firstAssetNameLazy(), alt: 'Portrait', width: 'medium', align: 'left', caption: '' } }] },
  { name: 'Features', icon: 'features', blurb: 'heading + list + box',
    blocks: [{ type: 'heading', props: { text: 'Features', level: 2 } },
             { type: 'list', props: { ordered: false, items: ['Fast', 'Simple', 'Ownable'] } },
             { type: 'box', props: { variant: 'soft', title: 'Note', lines: ['Everything lives in one file.'] } }] },
  { name: 'Pricing', icon: 'pricing', blurb: 'heading + list + button',
    blocks: [{ type: 'heading', props: { text: 'Pricing', level: 2 } },
             { type: 'list', props: { ordered: false, items: ['Starter — free', 'Pro — paid'] } },
             { type: 'button', props: { label: 'Choose a plan', style: 'pill', to: 'home' } }] },
  { name: 'Promo strip', icon: 'promo', blurb: 'strip + heading + button',
    blocks: [{ type: 'strip', props: { bg: '#e2e8e4', text: 'New drop out this week — **limited**', align: 'center', height: 'medium' } },
             { type: 'heading', props: { text: 'New drop', level: 2 } },
             { type: 'button', props: { label: 'See it', style: 'pill', to: 'home' } }] },
  { name: 'Photo gallery', icon: 'gallery', blurb: 'heading + gallery',
    blocks: [{ type: 'heading', props: { text: 'Gallery', level: 2 } },
             { type: 'gallery', props: { assets: [], columns: 3, caption: '' } }] },
  { name: 'Contact', icon: 'contact', blurb: 'contact card + social links',
    blocks: [{ type: 'contact_card', props: { lines: [{ label: 'Email', value: 'me@example.com', url: '' }] } },
             { type: 'social_links', props: { items: [{ network: 'Mastodon', url: 'https://', label: 'Mastodon' }] } }] }
];
/* the About Me preset needs a lazy asset: evaluated when the preset is rendered */
export function firstAssetNameLazy() { return firstAsset(); }

/* The schema's presets when loaded, else the client PRESETS (same order, so
   the drag presetId stays valid either way). */
export function activePresets() {
  return schemaPresets() || PRESETS;
}

export function renderPresets() {
  if (!SEC_BODY) return;
  SEC_BODY.innerHTML = '';
  var list = activePresets();
  for (var i = 0; i < list.length; i++) {
    var p = list[i];
    var row = mkEl('div', 'preset-row');
    setAttr(row, 'data-preset', String(i));
    row.appendChild(iconNode(ICONS[p.icon] ? p.icon : 'design'));
    row.appendChild(mkEl('span', 'preset-name', String(p.name || '')));
    row.appendChild(mkEl('span', 'preset-meta', String(p.blurb || '')));
    row.appendChild(mkEl('span', 'preset-blocks', ((p.blocks && p.blocks.length) || 0) + ' blocks'));
    bindPresetClick(row);
    bindPresetDrag(row, i);
    SEC_BODY.appendChild(row);
  }
}
export function bindPresetClick(rowNode) {
  rowNode.addEventListener('click', function (ev) {
    var i = Number(setAttrGet(rowNode, 'data-preset'));
    var list = activePresets();
    if (isNaN(i) || i < 0 || i >= list.length) return;
    var pg = currentPage();
    if (!pg) { setStatus('Add section refused', 'no page selected'); return; }
    /* insert after the selection when there is one, else append */
    var pos = (S.selectedIdx != null && S.selectedIdx >= 0 && S.selectedIdx < pg.blocks.length)
      ? S.selectedIdx + 1 : pg.blocks.length;
    if (!insertPresetAt(i, pos)) setStatus('Add section refused', 'the preset could not be inserted');
  });
}

export function bindPresetDrag(rowNode, i) {
  setAttr(rowNode, 'draggable', 'true');
  rowNode.addEventListener('dragstart', function (ev) {
    if (!ev.dataTransfer) return;
    try {
      ev.dataTransfer.setData('application/x-wxb-preset', String(i));
      ev.dataTransfer.effectAllowed = 'copy';
    } catch (e) { /* the click path still inserts the section */ }
  });
}