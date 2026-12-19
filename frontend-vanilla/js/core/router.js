// Minimal history-based router with parameter matching and guards.

let routes = [];
let rootEl = null;
let currentCleanup = null;
let currentPath = null;

export function navigate(path, { replace = false } = {}) {
  const target = new URL(path, window.location.origin);
  const url = target.pathname + target.search + target.hash;
  if (replace) window.history.replaceState({}, '', url);
  else window.history.pushState({}, '', url);
  resolve();
}

function compilePattern(pattern) {
  const keys = [];
  const regexStr = pattern
    .split('/')
    .map((part) => {
      if (part.startsWith(':')) {
        keys.push(part.slice(1));
        return '([^/]+)';
      }
      return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    })
    .join('/');
  return { regex: new RegExp(`^${regexStr}$`), keys };
}

export function setupRouter(routeList, mountEl) {
  routes = routeList.map((route) => ({ ...route, ...compilePattern(route.path) }));
  rootEl = mountEl;

  window.addEventListener('popstate', resolve);
  document.addEventListener('click', (event) => {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest && event.target.closest('a');
    if (!link) return;
    if (link.target && link.target !== '_self') return;
    if (link.hasAttribute('download')) return;
    const href = link.getAttribute('href');
    if (!href || href.startsWith('http') || href.startsWith('mailto:') || href.startsWith('tel:') || href.startsWith('#')) return;
    if (href.startsWith('javascript:')) return;
    event.preventDefault();
    navigate(href);
  });

  resolve();
}

function findRoute(pathname) {
  for (const route of routes) {
    const match = route.regex.exec(pathname);
    if (match) {
      const params = {};
      route.keys.forEach((key, i) => { params[key] = decodeURIComponent(match[i + 1]); });
      return { route, params };
    }
  }
  return null;
}

export async function resolve() {
  if (!rootEl) return;
  const pathname = window.location.pathname || '/';
  if (typeof currentCleanup === 'function') {
    try { currentCleanup(); } catch (err) { console.error(err); }
  }
  currentCleanup = null;
  currentPath = pathname;

  const found = findRoute(pathname);
  if (!found) {
    const notFound = routes.find((r) => r.fallback);
    if (notFound) {
      rootEl.innerHTML = '';
      await runRoute(notFound, {}, pathname);
    } else {
      rootEl.innerHTML = '<div class="container"><h2>Страница не найдена</h2></div>';
    }
    return;
  }
  await runRoute(found.route, found.params, pathname);
}

async function runRoute(route, params, pathname) {
  // Guard returns a redirect path or null.
  if (route.guard) {
    const redirect = route.guard(params);
    if (redirect) {
      navigate(redirect, { replace: true });
      return;
    }
  }
  rootEl.innerHTML = '';
  try {
    const result = await route.render(rootEl, params);
    if (typeof result === 'function') currentCleanup = result;
  } catch (err) {
    console.error(err);
    rootEl.innerHTML = '';
    const div = document.createElement('div');
    div.className = 'container error';
    div.textContent = 'Ошибка загрузки страницы';
    rootEl.appendChild(div);
  }
  // Close mobile / keep page top predictable on route change.
  if (window.location.pathname === pathname && pathname !== '/books' && !pathname.endsWith('/read')) {
    window.scrollTo(0, 0);
  }
}

export function getCurrentPath() {
  return currentPath;
}

export function reload() {
  if (currentCleanup) {
    try { currentCleanup(); } catch (_) { /* ignore */ }
    currentCleanup = null;
  }
  resolve();
}
