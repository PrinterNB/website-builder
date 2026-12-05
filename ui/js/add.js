import { mkEl, setAttr, setAttrGet, deepCopy, setStatus, blockName, SEC_BODY, ADD_BODY } from './dom.js';
import { iconNode } from './icons.js';
import { S, currentPage, pageKeys, markDirty, syncFields, firstAsset, firstAssetNames } from './state.js';
import { renderCards } from './cards.js';

/* ---------- 4. add elements (chips) + add sections (presets) ---------- */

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

export function renderChips() {
  if (!ADD_BODY) return;
  ADD_BODY.innerHTML = '';
  for (var r = 0; r < ELEMENT_ROWS.length; r++) {
    var rowDef = ELEMENT_ROWS[r];
    var row = mkEl('div', 'chip-row');
    var lab = mkEl('span', 'chip-row-label');
    lab.textContent = rowDef[0];
    row.appendChild(lab);
    var chips = rowDef[1];
    for (var ci = 0; ci < chips.length; ci++) {
      var type = chips[ci][0];
      var btn = mkEl('button', 'chip' + (type === 'custom_html' ? ' raw' : ''));
      setAttr(btn, 'data-block', type);
      btn.appendChild(iconNode(type));
      var tl = mkEl('span', 'tl');
      tl.textContent = chips[ci][1];
      btn.appendChild(tl);
      if (type === 'custom_html') {
        var rawTag = mkEl('span', 'tl');
        rawTag.textContent = 'raw';
        btn.appendChild(rawTag);
      }
      bindChipClick(btn);
      row.appendChild(btn);
    }
    ADD_BODY.appendChild(row);
  }
}
export function bindChipClick(btnNode) {
  btnNode.addEventListener('click', function (ev) {
    appendBlock(btnNode.getAttribute('data-block'));
  });
}

export function makeDefaultBlock(type) {
  var firstKey = pageKeys().length ? pageKeys()[0] : (S.currentKey || 'home');
  if (type === 'heading') return { type: 'heading', text: 'New heading', level: 1 };
  if (type === 'paragraph') return { type: 'paragraph', text: 'New paragraph. Supports **bold**, *italic*, [a link](to:' + firstKey + ') and [ext](https://example.com).' };
  if (type === 'image') return { type: 'image', asset: firstAsset(), alt: '', width: 'medium', align: 'center', caption: '' };
  if (type === 'button') return { type: 'button', label: 'Open', style: 'pill', to: firstKey };
  if (type === 'image_button') return { type: 'image_button', asset: firstAsset(), alt: '', label: 'Open', width: 'medium', shape: 'rounded', to: firstKey };
  if (type === 'divider') return { type: 'divider' };
  if (type === 'quote') return { type: 'quote', text: 'A thought worth quoting.', attribution: 'Someone' };
  if (type === 'contact_card') return { type: 'contact_card', lines: [{ label: 'Email', value: 'me@example.com', url: '' }] };
  if (type === 'social_links') return { type: 'social_links', items: [{ network: 'Mastodon', url: 'https://', label: 'Mastodon' }] };
  if (type === 'custom_html') return { type: 'custom_html', html: '<div class="custom-note">\n  <p>Replace this with your own markup.</p>\n</div>', css: '.custom-note {\n  padding: 12px;\n}' };
  if (type === 'strip') return { type: 'strip', bg: '#e9ede9', text: 'New strip — click here', align: 'center', height: 'medium' };
  if (type === 'gallery') return { type: 'gallery', assets: firstAssetNames(3), columns: 3, caption: '' };
  if (type === 'box') return { type: 'box', variant: 'outline', title: 'Note', lines: ['First line', 'Second line'] };
  if (type === 'list') return { type: 'list', ordered: false, items: ['First', 'Second', 'Third'] };
  if (type === 'video') return { type: 'video', url: 'https://www.youtube.com/watch?v=REPLACE_ME', title: 'Video' };
  if (type === 'anchor') return { type: 'anchor', name: 'section' };
  return { type: type };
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
  for (var i = 0; i < made.length; i++) pg.blocks.splice(pos + i, 0, made[i]);
  S.selectedIdx = pos + made.length - 1;
  S.dirty = true; markDirty();
  renderCards();
  var where = (pos === 0) ? 'at the top of page "' + S.currentKey + '"'
    : 'after "' + blockName(pg.blocks[pos - 1]) + '" on page "' + S.currentKey + '"';
  setStatus(label, made.length + ' block(s) inserted ' + where);
  return made.length;
}

export function appendBlock(type) {
  var pg = currentPage();
  if (!pg) return;
  syncFields();
  pg.blocks.push(makeDefaultBlock(type));
  S.selectedIdx = pg.blocks.length - 1;
  S.dirty = true; markDirty();
  renderCards();
  setStatus('Added', type + ' block at the end of page "' + S.currentKey + '"');
}

export function fillPresetAssets(blocksArr) {
  if (!blocksArr) return;
  for (var i = 0; i < blocksArr.length; i++) {
    var b = blocksArr[i];
    if (!b || typeof b !== 'object') continue;
    if ((b.type === 'image' || b.type === 'image_button') && (b.asset == null || b.asset === '')) {
      b.asset = firstAsset();
    }
    if (b.type === 'gallery' && (!Array.isArray(b.assets) || b.assets.length === 0)) {
      b.assets = firstAssetNames(3);
    }
  }
}

export var PRESETS = [
  { name: 'Welcome', icon: 'welcome', blurb: 'heading + intro + button',
    blocks: [{ type: 'heading', text: 'Welcome', level: 1 },
             { type: 'paragraph', text: 'A short intro paragraph. Supports **bold** and *italic*.' },
             { type: 'button', label: 'Get started', style: 'pill', to: 'home' }] },
  { name: 'About Me', icon: 'about', blurb: 'heading + paragraph + image',
    blocks: [{ type: 'heading', text: 'About me', level: 2 },
             { type: 'paragraph', text: 'Who I am and what I make.' },
             { type: 'image', asset: firstAssetNameLazy(), alt: 'Portrait', width: 'medium', align: 'left', caption: '' }] },
  { name: 'Features', icon: 'features', blurb: 'heading + list + box',
    blocks: [{ type: 'heading', text: 'Features', level: 2 },
             { type: 'list', ordered: false, items: ['Fast', 'Simple', 'Ownable'] },
             { type: 'box', variant: 'soft', title: 'Note', lines: ['Everything lives in one file.'] }] },
  { name: 'Pricing', icon: 'pricing', blurb: 'heading + list + button',
    blocks: [{ type: 'heading', text: 'Pricing', level: 2 },
             { type: 'list', ordered: false, items: ['Starter — free', 'Pro — paid'] },
             { type: 'button', label: 'Choose a plan', style: 'pill', to: 'home' }] },
  { name: 'Promo strip', icon: 'promo', blurb: 'strip + heading + button',
    blocks: [{ type: 'strip', bg: '#e2e8e4', text: 'New drop out this week — **limited**', align: 'center', height: 'medium' },
             { type: 'heading', text: 'New drop', level: 2 },
             { type: 'button', label: 'See it', style: 'pill', to: 'home' }] },
  { name: 'Photo gallery', icon: 'gallery', blurb: 'heading + gallery',
    blocks: [{ type: 'heading', text: 'Gallery', level: 2 },
             { type: 'gallery', assets: [], columns: 3, caption: '' }] },
  { name: 'Contact', icon: 'contact', blurb: 'contact card + social links',
    blocks: [{ type: 'contact_card', lines: [{ label: 'Email', value: 'me@example.com', url: '' }] },
             { type: 'social_links', items: [{ network: 'Mastodon', url: 'https://', label: 'Mastodon' }] }] }
];
/* the About Me preset needs a lazy asset: evaluated when the preset is rendered */
export function firstAssetNameLazy() { return firstAsset(); }

export function renderPresets() {
  if (!SEC_BODY) return;
  SEC_BODY.innerHTML = '';
  for (var i = 0; i < PRESETS.length; i++) {
    var p = PRESETS[i];
    var row = mkEl('div', 'preset-row');
    setAttr(row, 'data-preset', String(i));
    row.appendChild(iconNode(p.icon));
    row.appendChild(mkEl('span', 'preset-name', p.name));
    row.appendChild(mkEl('span', 'preset-meta', p.blurb));
    row.appendChild(mkEl('span', 'preset-blocks', p.blocks.length + ' blocks'));
    bindPresetClick(row);
    SEC_BODY.appendChild(row);
  }
}
export function bindPresetClick(rowNode) {
  rowNode.addEventListener('click', function (ev) {
    var i = Number(setAttrGet(rowNode, 'data-preset'));
    if (isNaN(i) || i < 0 || i >= PRESETS.length) return;
    var made = deepCopy(PRESETS[i].blocks);
    if (!made) return;
    fillPresetAssets(made);
    var n = insertBlocks(made, 'Section added', null);
    if (n === 0) setStatus('Add section refused', 'no page selected');
  });
}