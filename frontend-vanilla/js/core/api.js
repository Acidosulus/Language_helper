// Shared API helpers. nginx proxies /api/ to the API service.

export const API_URL = window.__API_URL__ || '/api';

export async function apiFetch(path, options = {}) {
  const url = path.startsWith('http') || path.startsWith('/api') ? path : `${API_URL}${path}`;
  const opts = { credentials: 'include', ...options };
  if (opts.body !== undefined && opts.body !== null && !(opts.body instanceof FormData)) {
    if (typeof opts.body !== 'string') {
      opts.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
      opts.body = JSON.stringify(opts.body);
    }
  }
  return fetch(url, opts);
}

export async function apiJson(path, options = {}) {
  const resp = await apiFetch(path, options);
  let data = null;
  const text = await resp.text();
  try {
    data = text ? JSON.parse(text) : null;
  } catch (_) {
    data = text;
  }
  if (!resp.ok) {
    const message = (data && typeof data === 'object' && data.detail) || (typeof data === 'string' && data) || `Request failed: ${resp.status}`;
    const err = new Error(message);
    err.status = resp.status;
    err.data = data;
    throw err;
  }
  return data;
}

export async function apiText(path, options = {}) {
  const resp = await apiFetch(path, options);
  const text = await resp.text();
  if (!resp.ok) {
    const err = new Error(text || `Request failed: ${resp.status}`);
    err.status = resp.status;
    throw err;
  }
  return text;
}

export function apiUrl(path) {
  if (!path) return '';
  if (path.startsWith('http') || path.startsWith('/api')) return path;
  return `${API_URL}${path}`;
}
