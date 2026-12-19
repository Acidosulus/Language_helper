// Tiny DOM builder used by all pages. No framework, just document.createElement.

function appendChild(parent, child) {
  if (child === null || child === undefined || child === false || child === true) return;
  if (Array.isArray(child)) {
    for (const item of child) appendChild(parent, item);
    return;
  }
  if (child instanceof Node) {
    parent.appendChild(child);
    return;
  }
  parent.appendChild(document.createTextNode(String(child)));
}

export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  if (attrs) {
    for (const [key, value] of Object.entries(attrs)) {
      if (value === null || value === undefined || value === false) continue;
      if (key === 'className' || key === 'class') {
        el.className = value;
      } else if (key === 'style') {
        if (typeof value === 'string') {
          el.style.cssText = value;
        } else {
          for (const [prop, val] of Object.entries(value)) {
            if (val === null || val === undefined) continue;
            if (prop.startsWith('--')) el.style.setProperty(prop, val);
            else el.style[prop] = val;
          }
        }
      } else if (key === 'dataset') {
        for (const [prop, val] of Object.entries(value)) {
          if (val !== null && val !== undefined) el.dataset[prop] = val;
        }
      } else if (key === 'ref') {
        if (typeof value === 'function') value(el);
      } else if (key.startsWith('on') && typeof value === 'function') {
        el.addEventListener(key.slice(2).toLowerCase(), value);
      } else if (key === 'value') {
        el.value = value;
      } else if (key === 'checked' || key === 'disabled' || key === 'selected' || key === 'multiple' || key === 'required' || key === 'readOnly') {
        if (key === 'readOnly') el.readOnly = !!value;
        else if (key === 'required') el.required = !!value;
        else el[key] = !!value;
      } else if (value === true) {
        el.setAttribute(key, '');
      } else {
        el.setAttribute(key, value);
      }
    }
  }
  for (const child of children) appendChild(el, child);
  return el;
}

export function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

export function mount(el, ...children) {
  clear(el);
  for (const child of children) appendChild(el, child);
  return el;
}

export function fragment(...children) {
  const frag = document.createDocumentFragment();
  for (const child of children) appendChild(frag, child);
  return frag;
}

export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// Parse an HTML string into a DocumentFragment. Use only for trusted markup
// assembled from escaped values.
export function fromHtml(htmlString) {
  const tpl = document.createElement('template');
  tpl.innerHTML = htmlString.trim();
  return tpl.content;
}
