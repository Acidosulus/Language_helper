// Auth store: plain module state with subscribers.

import { apiJson, apiFetch } from './api.js';

let user = null;
let ready = false;
const listeners = new Set();

export function getUser() {
  return user;
}

export function isReady() {
  return ready;
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function setUser(next) {
  user = next;
  for (const fn of listeners) {
    try { fn(user); } catch (err) { console.error(err); }
  }
}

export async function checkAuth() {
  try {
    const data = await apiJson('/me');
    if (data && data.authenticated) {
      setUser({
        username: data.user,
        email: data.email,
        is_admin: !!data.is_admin,
      });
    } else {
      setUser(null);
    }
  } catch (error) {
    console.error('Auth check failed:', error);
    setUser(null);
  } finally {
    ready = true;
  }
  return user;
}

export async function login(username, password) {
  const formData = new FormData();
  formData.append('username', username);
  formData.append('password', password);
  try {
    const response = await apiFetch('/login', { method: 'POST', body: formData });
    const data = await response.json();
    if (response.ok) {
      setUser({ username: data.user, is_admin: !!data.is_admin });
      return { success: true };
    }
    return { success: false, error: data.detail || 'Login failed' };
  } catch (error) {
    console.error('Login error:', error);
    return { success: false, error: 'Network error' };
  }
}

export async function register(username, password) {
  const formData = new FormData();
  formData.append('username', username);
  formData.append('password', password);
  try {
    const response = await apiFetch('/register', { method: 'POST', body: formData });
    const data = await response.json();
    if (response.ok) return { success: true };
    return { success: false, error: data.detail || 'Registration failed' };
  } catch (error) {
    console.error('Registration error:', error);
    return { success: false, error: 'Network error' };
  }
}

export async function logout() {
  try {
    await apiFetch('/logout', { method: 'POST' });
    setUser(null);
    return { success: true };
  } catch (error) {
    console.error('Logout error:', error);
    return { success: false, error: 'Logout failed' };
  }
}
