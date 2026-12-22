import { h, mount } from '../core/dom.js';
import { apiFetch, apiUrl } from '../core/api.js';

function formatSize(bytes) {
  if (bytes == null) return '';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function readFolderIdFromUrl() {
  const raw = new URLSearchParams(window.location.search).get('folder');
  if (!raw) return null;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

export async function renderFilesPage(root) {
  const state = {
    folderId: readFolderIdFromUrl(),
    breadcrumbs: [],
    items: [],
    loading: true,
    error: '',
    actionError: '',
    uploading: false,
    uploadProgress: '',
    creating: false,
    deletingId: null,
    newFolderName: '',
  };
  const host = h('div', { className: 'container mt-4' });
  root.appendChild(host);

  let dragDepth = 0;

  function setDragActive(active) {
    const zone = host.querySelector('.file-dropzone');
    if (zone) zone.classList.toggle('drag-active', active);
  }

  function hasFiles(event) {
    const types = event.dataTransfer && event.dataTransfer.types;
    return types && Array.from(types).includes('Files');
  }

  host.addEventListener('dragenter', (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    dragDepth += 1;
    setDragActive(true);
  });
  host.addEventListener('dragover', (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
  });
  host.addEventListener('dragleave', (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) setDragActive(false);
  });
  host.addEventListener('drop', (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    dragDepth = 0;
    setDragActive(false);
    const files = event.dataTransfer && event.dataTransfer.files;
    if (files && files.length) uploadFiles(files);
  });

  function pickFiles() {
    if (state.uploading) return;
    const input = document.createElement('input');
    input.type = 'file';
    input.multiple = true;
    input.style.display = 'none';
    input.addEventListener('change', () => {
      const files = Array.from(input.files || []);
      input.remove();
      if (files.length) uploadFiles(files);
    });
    document.body.appendChild(input);
    input.click();
  }

  async function readError(resp, fallback) {
    try {
      const data = await resp.json();
      if (data && data.detail) return data.detail;
    } catch (_) { /* ignore */ }
    return fallback;
  }

  async function load(showLoading = false) {
    if (showLoading) {
      state.loading = true;
      render();
    }
    state.error = '';
    try {
      const query = state.folderId != null ? `?folder_id=${state.folderId}` : '';
      const resp = await apiFetch(`/files${query}`);
      if (!resp.ok) {
        throw new Error(await readError(resp, `Failed to load files (${resp.status})`));
      }
      const data = await resp.json();
      state.breadcrumbs = data.breadcrumbs || [];
      state.items = data.items || [];
    } catch (err) {
      console.error('Failed to load files:', err);
      state.error = err.message || 'Failed to load files';
    } finally {
      state.loading = false;
      render();
    }
  }

  async function uploadFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length || state.uploading) return;
    state.uploading = true;
    state.actionError = '';
    state.uploadProgress = `Uploading 0/${files.length}…`;
    render();

    const errors = [];
    for (let i = 0; i < files.length; i += 1) {
      const file = files[i];
      state.uploadProgress = `Uploading ${i + 1}/${files.length}: ${file.name}`;
      render();
      const form = new FormData();
      form.append('file', file);
      if (state.folderId != null) form.append('folder_id', String(state.folderId));
      try {
        const resp = await apiFetch('/files/upload', { method: 'POST', body: form });
        if (!resp.ok) {
          throw new Error(await readError(resp, `Upload failed (${resp.status})`));
        }
      } catch (err) {
        console.error('File upload failed:', err);
        errors.push(`${file.name}: ${err.message}`);
      }
    }

    state.uploading = false;
    state.uploadProgress = '';
    if (errors.length) state.actionError = errors.join('; ');
    await load();
  }

  async function handleCreateFolder(event) {
    event.preventDefault();
    if (state.creating) return;
    const name = state.newFolderName.trim();
    if (!name) {
      state.actionError = 'Folder name is required';
      render();
      return;
    }
    state.creating = true;
    state.actionError = '';
    render();
    try {
      const resp = await apiFetch('/files/folders', {
        method: 'POST',
        body: { name, parent_id: state.folderId },
      });
      if (!resp.ok) {
        throw new Error(await readError(resp, `Failed to create folder (${resp.status})`));
      }
      state.newFolderName = '';
      state.creating = false;
      await load();
    } catch (err) {
      console.error('Failed to create folder:', err);
      state.actionError = err.message || 'Failed to create folder';
      state.creating = false;
      render();
    }
  }

  async function handleDelete(item) {
    const kind = item.is_folder ? 'folder' : 'file';
    const extra = item.is_folder ? ' and all its contents' : '';
    if (!window.confirm(`Delete ${kind} "${item.name}"${extra}?`)) return;
    state.deletingId = item.id;
    state.actionError = '';
    render();
    try {
      const resp = await apiFetch(`/files/${item.id}`, { method: 'DELETE' });
      if (!resp.ok) {
        throw new Error(await readError(resp, `Delete failed (${resp.status})`));
      }
      state.deletingId = null;
      await load();
    } catch (err) {
      console.error('Failed to delete item:', err);
      state.actionError = err.message || 'Failed to delete item';
      state.deletingId = null;
      render();
    }
  }

  function renderBreadcrumbs() {
    const parts = [h('a', { href: '/files' }, 'Root')];
    const lastIndex = state.breadcrumbs.length - 1;
    state.breadcrumbs.forEach((crumb, index) => {
      parts.push(h('span', { className: 'sep' }, '/'));
      if (index === lastIndex) {
        parts.push(h('span', null, crumb.name));
      } else {
        parts.push(h('a', { href: `/files?folder=${crumb.id}` }, crumb.name));
      }
    });
    return h('nav', { className: 'file-breadcrumbs' }, parts);
  }

  function renderItem(item) {
    return h('div', { className: 'list-group-item' },
      h('div', { className: 'd-flex justify-content-between align-items-center gap-2' },
        h('div', { className: 'd-flex align-items-center gap-2' },
          h('span', null, item.is_folder ? '📁' : '📄'),
          item.is_folder
            ? h('a', { href: `/files?folder=${item.id}`, className: 'file-name-link' }, item.name)
            : h('span', { className: 'file-name-link' }, item.name),
          !item.is_folder && item.size != null
            ? h('small', { className: 'text-muted' }, formatSize(item.size))
            : null,
        ),
        h('div', { className: 'd-flex gap-2' },
          !item.is_folder
            ? h('a', {
                href: apiUrl(`/files/${item.id}/download`),
                className: 'btn btn-sm btn-outline-primary',
                download: item.name,
              }, 'Download')
            : null,
          h('button', {
            type: 'button',
            className: 'btn btn-sm btn-outline-secondary',
            disabled: state.deletingId === item.id,
            onclick: () => handleDelete(item),
          }, state.deletingId === item.id ? 'Deleting…' : 'Delete'),
        ),
      ),
    );
  }

  function render() {
    mount(host);
    if (state.loading) {
      host.className = 'container mt-5 text-center';
      mount(host,
        h('div', { className: 'spinner-border text-primary', role: 'status' },
          h('span', { className: 'visually-hidden' }, 'Loading...')),
        h('p', { className: 'mt-2' }, 'Loading files...'),
      );
      return;
    }
    host.className = 'container mt-4';
    if (state.error) {
      mount(host, h('div', { className: 'alert alert-danger' }, `Error: ${state.error}`));
      return;
    }
    mount(host,
      h('h2', null, 'Files'),
      renderBreadcrumbs(),
      h('div', { className: 'd-flex flex-wrap gap-2 mb-3' },
        h('form', { className: 'd-flex gap-2', onsubmit: handleCreateFolder },
          h('input', {
            type: 'text',
            className: 'form-control',
            placeholder: 'Folder name',
            value: state.newFolderName,
            disabled: state.creating,
            oninput: (event) => { state.newFolderName = event.target.value; },
          }),
          h('button', {
            type: 'submit',
            className: 'btn btn-primary',
            disabled: state.creating,
          }, state.creating ? 'Creating…' : 'Create Folder'),
        ),
      ),
      state.actionError ? h('div', { className: 'alert alert-danger', role: 'alert' }, state.actionError) : null,
      h('div', {
        className: 'file-dropzone',
        onclick: pickFiles,
        role: 'button',
        tabindex: '0',
      }, state.uploading
        ? (state.uploadProgress || 'Uploading…')
        : 'Drag and drop files here to upload (or click to choose files)'),
      state.items.length
        ? h('div', { className: 'list-group' }, state.items.map(renderItem))
        : h('p', { className: 'text-muted' }, 'This folder is empty.'),
    );
  }

  render();
  await load();
}
