import { S } from './state.js';

/* inline SVG icons (no icon font, nothing external) */
export var ICONS = {
  heading: '<text x="4" y="15" font-size="13" fill="currentColor" stroke="none">H</text>',
  paragraph: '<text x="5" y="15" font-size="14" fill="currentColor" stroke="none">¶</text>',
  image: '<rect x="3" y="4" width="14" height="12" rx="1.5"/><circle cx="7" cy="8" r="1.6" fill="currentColor" stroke="none"/><path d="M5 14l4-4 3 3 2-2 3 3"/>',
  button: '<rect x="3" y="7" width="14" height="7" rx="3.5"/>',
  image_button: '<rect x="3" y="3" width="14" height="8" rx="1"/><rect x="5" y="13" width="10" height="5" rx="2.5"/>',
  strip: '<rect x="2" y="7" width="16" height="6" rx="2"/><path d="M5 10h10"/>',
  divider: '<path d="M3 10h14" stroke-dasharray="3 2"/>',
  quote: '<path d="M6 5v8M13 5v8"/>',
  box: '<rect x="4" y="4" width="12" height="12" rx="2"/><path d="M7 8h6M7 11h4"/>',
  gallery: '<rect x="2" y="4" width="7" height="7" rx="1"/><rect x="11" y="4" width="7" height="7" rx="1"/><rect x="2" y="13" width="7" height="4" rx="1"/><rect x="11" y="13" width="7" height="4" rx="1"/>',
  video: '<rect x="3" y="5" width="14" height="10" rx="1.5"/><path d="M9 8L13 10L9 12Z" fill="currentColor" stroke="none"/>',
  list: '<path d="M8 6h8M8 11h8M8 16h8"/><circle cx="4.6" cy="6" r="1.2" fill="currentColor" stroke="none"/><circle cx="4.6" cy="11" r="1.2" fill="currentColor" stroke="none"/><circle cx="4.6" cy="16" r="1.2" fill="currentColor" stroke="none"/>',
  anchor: '<circle cx="10" cy="5" r="2"/><path d="M10 7v8"/><path d="M5 14q5 4 10 0"/>',
  custom_html: '<path d="M7 6L3 10L7 14"/><path d="M13 6L17 10L13 14"/><path d="M11 6L9 14"/>',
  social_links: '<circle cx="5" cy="10" r="1.8" fill="currentColor" stroke="none"/><circle cx="14" cy="5" r="1.8" fill="currentColor" stroke="none"/><circle cx="14" cy="15" r="1.8" fill="currentColor" stroke="none"/><path d="M7 9l5-3M7 11l5 3"/>',
  contact_card: '<rect x="3" y="4" width="14" height="12" rx="1.5"/><path d="M6 8h8M6 11h6"/>',
  design: '<rect x="3" y="6" width="14" height="10" rx="1.5"/><path d="M5 4h6v2"/>',
  welcome: '<rect x="3" y="4" width="14" height="5" rx="1"/><path d="M5 12h9M6 15h7"/><rect x="4" y="16" width="9" height="3" rx="1.5"/>',
  about: '<circle cx="6" cy="6" r="2.4"/><path d="M4 12h8M4 15h6"/><rect x="12" y="9" width="6" height="6" rx="1"/>',
  features: '<path d="M4 5h11M7 9h8M7 13h8"/><rect x="12" y="15" width="6" height="4" rx="1"/>',
  pricing: '<path d="M4 5h11"/><circle cx="5.5" cy="9" r="1.1" fill="currentColor" stroke="none"/><circle cx="5.5" cy="13" r="1.1" fill="currentColor" stroke="none"/><path d="M8 9h7M8 13h7"/><rect x="6" y="16" width="8" height="3" rx="1.5"/>',
  promo: '<rect x="2" y="5" width="16" height="5" rx="1.5"/><path d="M4 13h9"/><rect x="5" y="16" width="7" height="3" rx="1.5"/>',
  contact: '<rect x="3" y="4" width="9" height="10" rx="1.5"/><path d="M5 7h5M5 10h4"/><circle cx="15" cy="14" r="1.8" fill="currentColor" stroke="none"/><path d="M12 15h6"/>'
};
export function iconNode(name) {
  var s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 20 20');
  s.setAttribute('aria-hidden', 'true');
  s.setAttribute('fill', 'none');
  s.setAttribute('stroke', 'currentColor');
  s.setAttribute('stroke-width', '1.6');
  s.setAttribute('stroke-linecap', 'round');
  s.setAttribute('stroke-linejoin', 'round');
  s.innerHTML = ICONS[name] || '';
  return s;
}

/* The icon for a block type: the schema's icon key when it exists in ICONS,
   else the type name itself, else a neutral glyph -- never an empty svg. */
export function blockIcon(type) {
  var st = schemaTypes();
  var name = String(type);
  if (st) {
    for (var i = 0; i < st.length; i++) {
      if (st[i] && st[i].type === type && st[i].icon && ICONS[st[i].icon]) { name = st[i].icon; break; }
    }
  }
  if (!ICONS[name] && ICONS[type]) name = String(type);
  return iconNode(ICONS[name] ? name : 'design');
}

export var TYPE_LABELS = {
  heading: 'Heading', paragraph: 'Paragraph', image: 'Image', button: 'Button',
  image_button: 'Photo button', strip: 'Strip', divider: 'Divider', quote: 'Quote',
  box: 'Box', gallery: 'Gallery', video: 'Video', list: 'List', anchor: 'Anchor',
  custom_html: 'Custom HTML', social_links: 'Social links', contact_card: 'Contact card'
};

export function typeNameLabel(t) { return typeLabel(t); }

/* Fallback type list -- used only until/if /api/schema loads. The schema is
   the single source of truth for the type list; these constants just keep the
   editor working when the server is unreachable. */
export var FALLBACK_TYPES = ['heading', 'paragraph', 'image', 'button', 'image_button',
                             'divider', 'quote', 'contact_card', 'social_links', 'custom_html',
                             'strip', 'gallery', 'box', 'list', 'video', 'anchor'];

export function schemaTypes() {
  return (S.schema && Array.isArray(S.schema.types)) ? S.schema.types : null;
}
export function knownTypes() {
  var st = schemaTypes();
  if (st) {
    var out = [];
    for (var i = 0; i < st.length; i++) out.push(st[i].type);
    return out;
  }
  return FALLBACK_TYPES;
}
export function typeLabel(t) {
  var st = schemaTypes();
  if (st) {
    for (var i = 0; i < st.length; i++) if (st[i].type === t) return st[i].label;
  }
  return TYPE_LABELS[t] || t;
}