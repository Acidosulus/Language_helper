import { h, mount, clear } from '../core/dom.js';
import { apiFetch, apiUrl } from '../core/api.js';
import { getUser, login, register } from '../core/auth.js';
import { navigate } from '../core/router.js';
import { createSearchBar } from '../components/search-bar.js';

export async function renderHomePage(root) {
  let data = null;
  let loading = true;
  let error = '';
  let editMode = false;
  let showForm = false;
  let formRowId = null;
  let formTileIndex = 1;
  let editingTileId = null;
  let iconFile = null;
  let gridScale = (() => {
    const saved = parseFloat(localStorage.getItem('startGridScale'));
    return Number.isFinite(saved) && saved > 0 ? saved : 1;
  })();

  const wrapper = h('div');
  mount(root, wrapper);

  const container = h('div', { className: 'container home-container' });
  const grid = h('div', { className: 'start-grid' });
  const toolbar = h('div', { className: 'start-grid-toolbar' });
  const sizer = h('div', { className: 'start-grid-sizer' });
  const inner = h('div', { className: 'start-grid-inner' });
  const zoomControls = h('div', { className: 'grid-zoom-controls', role: 'group', 'aria-label': 'Масштаб сетки' });
  const zoomLabel = h('span', { className: 'zoom-label', 'aria-live': 'polite' }, `${Math.round(gridScale * 100)}%`);
  const bottomBar = h('div', { className: 'start-grid-bottombar', role: 'toolbar', 'aria-label': 'Действия стартовой страницы' });
  const modalBackdrop = h('div', { className: 'lh-modal-backdrop' });
  const modal = h('div', { className: 'lh-modal' });

  const formInputs = {
    name: h('input', { type: 'text', required: true }),
    hyperlink: h('input', { type: 'url' }),
    onclick: h('input', { type: 'text' }),
    icon: h('input', { type: 'text', placeholder: 'example.png' }),
    file: h('input', { type: 'file', accept: 'image/*', onchange: (e) => { iconFile = e.target.files && e.target.files[0] ? e.target.files[0] : null; } }),
    color: h('input', { type: 'color', value: '#222' }),
    tileIndex: h('input', { type: 'number', min: '1', value: '1' }),
  };
  const modalTitle = h('h3');

  function updateSizer() {
    const height = (inner.offsetHeight || 0) * gridScale;
    sizer.style.height = `${height}px`;
  }

  function applyScale() {
    inner.style.width = '100%';
    inner.style.transformOrigin = 'top left';
    inner.style.transform = `scale(${gridScale})`;
    zoomLabel.textContent = `${Math.round(gridScale * 100)}%`;
    updateSizer();
  }

  function changeScale(delta) {
    gridScale = Math.min(2.5, Math.max(0.1, Math.round((gridScale + delta) * 10) / 10));
    try { localStorage.setItem('startGridScale', String(gridScale)); } catch (_) { /* ignore */ }
    applyScale();
  }

  function openCreateForm(rowId, index) {
    editingTileId = null;
    formRowId = rowId;
    formTileIndex = index || 1;
    formInputs.name.value = '';
    formInputs.hyperlink.value = '';
    formInputs.onclick.value = '';
    formInputs.icon.value = '';
    formInputs.color.value = '#222';
    formInputs.tileIndex.value = String(formTileIndex);
    formInputs.file.value = '';
    iconFile = null;
    modalTitle.textContent = 'Добавить плитку';
    showForm = true;
    modalBackdrop.style.display = 'flex';
    inner.style.pointerEvents = 'none';
  }

  function openEditForm(rowId, index, tile) {
    editingTileId = Number(tile.tile_id);
    formRowId = rowId;
    formTileIndex = index || Number(tile.tile_index) || 1;
    formInputs.name.value = tile.name || '';
    formInputs.hyperlink.value = tile.hyperlink || '';
    formInputs.onclick.value = tile.onclick || '';
    formInputs.icon.value = tile.icon || '';
    formInputs.color.value = tile.color || '#222';
    formInputs.tileIndex.value = String(formTileIndex);
    formInputs.file.value = '';
    iconFile = null;
    modalTitle.textContent = 'Изменить плитку';
    showForm = true;
    modalBackdrop.style.display = 'flex';
    inner.style.pointerEvents = 'none';
  }

  function closeForm() {
    showForm = false;
    modalBackdrop.style.display = 'none';
    inner.style.pointerEvents = 'auto';
  }

  async function refreshStartPage() {
    try {
      const resp = await apiFetch('/start_page');
      if (resp.ok) {
        data = await resp.json();
        renderGrid();
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function submitForm(e) {
    e.preventDefault();
    const formValues = {
      tile_id: editingTileId,
      name: formInputs.name.value,
      hyperlink: formInputs.hyperlink.value,
      onclick: formInputs.onclick.value,
      icon: formInputs.icon.value,
      color: formInputs.color.value,
    };
    const tileIndexValue = Number(formInputs.tileIndex.value) || 1;
    try {
      let uploadedIconName = formValues.icon;
      if (iconFile) {
        const fd = new FormData();
        fd.append('file', iconFile);
        fd.append('filename', iconFile.name);
        const up = await apiFetch('/icons/upload', { method: 'POST', body: fd });
        if (!up.ok) throw new Error(await up.text());
        const upres = await up.json();
        uploadedIconName = upres.filename || iconFile.name;
      }

      if (formValues.tile_id) {
        const resp = await apiFetch('/tiles', {
          method: 'PUT',
          body: {
            tile_id: formValues.tile_id,
            name: formValues.name,
            hyperlink: formValues.hyperlink,
            onclick: formValues.onclick,
            icon: uploadedIconName,
            color: formValues.color,
          },
        });
        if (!resp.ok) throw new Error(await resp.text());
        await apiFetch('/tiles/order', {
          method: 'POST',
          body: { row_id: formRowId, tile_id: formValues.tile_id, tile_index: tileIndexValue },
        });
      } else {
        const resp = await apiFetch('/tiles', {
          method: 'POST',
          body: {
            row_id: formRowId,
            tile_index: tileIndexValue,
            name: formValues.name,
            hyperlink: formValues.hyperlink,
            onclick: formValues.onclick,
            icon: uploadedIconName,
            color: formValues.color,
          },
        });
        if (!resp.ok) throw new Error(await resp.text());
      }
      closeForm();
      await refreshStartPage();
    } catch (err) {
      console.error('Save tile failed', err);
      alert('Ошибка сохранения плитки');
    }
  }

  async function deleteTile(tileId) {
    if (!window.confirm('Удалить плитку?')) return;
    try {
      const resp = await apiFetch(`/tiles/${tileId}`, { method: 'DELETE' });
      if (!resp.ok) throw new Error(await resp.text());
      await refreshStartPage();
    } catch (e) {
      console.error(e);
      alert('Ошибка удаления плитки');
    }
  }

  async function addRow() {
    const name = prompt('Название ряда:', 'Новый ряд');
    if (!name) return;
    try {
      const resp = await apiFetch('/rows', {
        method: 'POST',
        body: { row_name: name, row_type: 0, row_index: 0, page_id: 1 },
      });
      if (!resp.ok) throw new Error(await resp.text());
      await refreshStartPage();
    } catch (e) {
      console.error(e);
      alert('Не удалось добавить ряд');
    }
  }

  async function removeRow(rowId) {
    if (!window.confirm('Удалить ряд и все его плитки?')) return;
    try {
      const resp = await apiFetch(`/rows/${rowId}`, { method: 'DELETE' });
      if (!resp.ok) throw new Error(await resp.text());
      await refreshStartPage();
    } catch (e) {
      console.error(e);
      alert('Не удалось удалить ряд');
    }
  }

  function reorderTile(rowId, tileId, targetIndex) {
    return apiFetch('/tiles/order', {
      method: 'POST',
      body: { row_id: Number(rowId), tile_id: Number(tileId), tile_index: targetIndex },
    }).then(() => refreshStartPage()).catch(console.error);
  }

  function handleDrop(e, rowId, fallbackIndex) {
    if (!editMode) return;
    try {
      const payload = JSON.parse(e.dataTransfer.getData('text/plain'));
      if (!payload || !payload.tile_id) return;
      const targetIndex = Number(e.currentTarget?.dataset?.tileIndex) || fallbackIndex || 1;
      reorderTile(rowId, payload.tile_id, targetIndex);
    } catch (_) { /* ignore */ }
  }

  function renderGrid() {
    const rows = (data?.rows || []).slice().sort((a, b) => Number(a.row_index) - Number(b.row_index));
    const globalCols = rows.reduce((max, row) => {
      const tilesSorted = (row.tiles || []).slice();
      const rowMax = tilesSorted.length
        ? Math.max(...tilesSorted.map((t) => Number(t.tile_index) || 0))
        : 0;
      return Math.max(max, rowMax);
    }, 1);

    grid.style.setProperty('--cols', String(globalCols));
    grid.style.setProperty('--gap', '8px');

    const rowsEls = rows.map((row) => {
      const tilesSorted = (row.tiles || []).slice().sort((a, b) => Number(a.tile_index) - Number(b.tile_index));
      const mapByIndex = new Map(tilesSorted.map((t) => [Number(t.tile_index), t]));

      const rowEl = h('div', {
        className: 'start-row',
        ondragover: (e) => { if (editMode) { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; } },
        ondrop: (e) => {
          if (!editMode) return;
          const payload = (() => { try { return JSON.parse(e.dataTransfer.getData('text/plain')); } catch (_) { return null; } })();
          if (!payload || !payload.tile_id) return;
          const targetIndex = Number(e.target?.dataset?.tileIndex) || 1;
          reorderTile(row.row_id, payload.tile_id, targetIndex);
        },
      });

      if (editMode) {
        rowEl.appendChild(h('div', { className: 'row-actions' },
          h('button', {
            className: 'tile-action delete',
            title: 'Удалить ряд',
            onclick: () => removeRow(Number(row.row_id)),
          }, 'Удалить ряд'),
        ));
      }

      const gap = 8;
      const tilesEl = h('div', {
        className: 'tiles',
        role: 'list',
        style: {
          '--cols': String(globalCols),
          '--gap': `${gap}px`,
          '--tile-size': `calc((100% - ${(globalCols - 1) * gap}px) / ${globalCols})`,
        },
      });

      for (let idx = 1; idx <= globalCols; idx += 1) {
        const tile = mapByIndex.get(idx);
        if (!tile) {
          const placeholder = h('div', {
            className: 'tile placeholder',
            'aria-hidden': 'true',
            dataset: { tileIndex: String(idx) },
            ondragover: (e) => { if (editMode) { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; } },
            ondrop: (e) => handleDrop(e, Number(row.row_id), idx),
          });
          if (editMode) {
            placeholder.appendChild(h('button', {
              type: 'button',
              className: 'tile-action add',
              title: 'Добавить плитку',
              onclick: () => openCreateForm(Number(row.row_id), idx),
            }, '+'));
          }
          tilesEl.appendChild(placeholder);
          continue;
        }

        const iconSrc = apiUrl(`/tile_icon?file_name=${encodeURIComponent(tile.icon)}`);
        const tileEl = h('div', {
          className: 'tile',
          style: { backgroundColor: tile.color || '#222' },
          title: tile.name,
          role: 'listitem',
          draggable: editMode ? 'true' : 'false',
          dataset: { tileIndex: String(idx) },
          ondragstart: (e) => {
            if (!editMode) return;
            e.dataTransfer.setData('text/plain', JSON.stringify({ tile_id: Number(tile.tile_id) }));
            e.dataTransfer.effectAllowed = 'move';
          },
        },
          h('a', {
            href: tile.hyperlink || '#',
            target: '_blank',
            rel: 'noopener noreferrer',
            className: 'tile-link',
            'aria-label': tile.name,
            onclick: () => {
              if (editMode) return;
              apiFetch('/activity/tile-click', {
                method: 'POST',
                body: {
                  tile_id: Number(tile.tile_id),
                  tile_name: tile.name,
                  url: tile.hyperlink || '',
                },
                keepalive: true,
              }).catch(() => {});
            },
          },
            h('div', { className: 'tile-img-wrap' },
              h('img', { src: iconSrc, alt: tile.name, onerror: () => {} }),
            ),
          ),
        );
        if (editMode) {
          tileEl.appendChild(h('div', { className: 'tile-actions' },
            h('button', {
              className: 'tile-action edit',
              title: 'Изменить',
              onclick: () => openEditForm(Number(row.row_id), idx, tile),
            }, '✎'),
            h('button', {
              className: 'tile-action delete',
              title: 'Удалить',
              onclick: () => deleteTile(Number(tile.tile_id)),
            }, '✕'),
          ));
        }
        tilesEl.appendChild(tileEl);
      }

      rowEl.appendChild(tilesEl);
      return rowEl;
    });

    mount(inner, rowsEls);
    applyScale();
    requestAnimationFrame(updateSizer);
  }

  function renderBottomBar() {
    const user = getUser();
    if (!user) {
      mount(bottomBar);
      return;
    }
    const buttons = editMode
      ? [
          h('button', { className: 'nav-button', onclick: addRow }, 'Добавить ряд'),
          h('button', { className: 'nav-button secondary', onclick: () => { editMode = false; renderGrid(); renderBottomBar(); } }, 'Отменить'),
        ]
      : [h('button', { className: 'nav-button', onclick: () => { editMode = true; renderGrid(); renderBottomBar(); } }, 'Редактировать плитки')];
    mount(bottomBar, h('div', { className: 'bar-inner' }, buttons));
  }

  function buildModal() {
    modal.appendChild(modalTitle);
    const form = h('form', { className: 'tile-form', onsubmit: submitForm },
      h('label', null, 'Заголовок', formInputs.name),
      h('label', null, 'Ссылка', formInputs.hyperlink),
      h('label', null, 'OnClick (JS)', formInputs.onclick),
      h('label', null, 'Имя иконки (filename)', formInputs.icon),
      h('label', null, 'Загрузить иконку', formInputs.file),
      h('label', null, 'Цвет плитки', formInputs.color),
      h('label', null, 'Позиция в ряду', formInputs.tileIndex),
      h('div', { className: 'modal-actions' },
        h('button', { type: 'button', onclick: closeForm }, 'Отмена'),
        h('button', { type: 'submit', className: 'nav-button' }, 'Сохранить'),
      ),
    );
    modal.appendChild(form);
  }

  buildModal();
  modalBackdrop.appendChild(modal);
  modalBackdrop.style.display = 'none';
  modalBackdrop.addEventListener('click', closeForm);
  modal.addEventListener('click', (e) => e.stopPropagation());

  zoomControls.append(
    h('button', { type: 'button', className: 'zoom-btn', title: 'Уменьшить масштаб', onclick: () => changeScale(-0.1) }, '−'),
    zoomLabel,
    h('button', { type: 'button', className: 'zoom-btn', title: 'Увеличить масштаб', onclick: () => changeScale(+0.1) }, '+'),
  );

  grid.append(toolbar, sizer, inner, zoomControls, bottomBar);

  const renderPage = () => {
    clear(wrapper);
    if (loading) {
      wrapper.appendChild(h('div', { className: 'loading' }, 'Загрузка...'));
      return;
    }
    if (error) {
      const user = getUser();
      wrapper.appendChild(h('div', { className: 'container' },
        h('h2', null, 'Стартовая страница'),
        h('div', { className: 'error' }, error),
        !user ? h('p', { className: 'text-muted' }, 'Похоже, вы не авторизованы. Пожалуйста, выполните вход.') : null,
      ));
      return;
    }
    mount(container,
      h('div', { className: 'home-top' }, createSearchBar()),
      grid,
    );
    wrapper.appendChild(container);
    wrapper.appendChild(modalBackdrop);
    renderGrid();
    renderBottomBar();
  };

  renderPage();

  const resizeHandler = () => updateSizer();
  window.addEventListener('resize', resizeHandler);
  let ro = null;
  if (window.ResizeObserver) {
    ro = new ResizeObserver(() => updateSizer());
    ro.observe(inner);
  }

  try {
    const resp = await apiFetch('/start_page');
    if (!resp.ok) {
      const text = await resp.text();
      throw new Error(text || `Failed to load start page: ${resp.status}`);
    }
    data = await resp.json();
  } catch (e) {
    console.error(e);
    error = 'Не удалось загрузить стартовую страницу. Войдите в систему и попробуйте снова.';
  } finally {
    loading = false;
  }
  renderPage();

  return () => {
    window.removeEventListener('resize', resizeHandler);
    if (ro) ro.disconnect();
  };
}

export async function renderLoginPage(root) {
  const username = h('input', { type: 'text', required: true });
  const password = h('input', { type: 'password', required: true });
  const errorBox = h('div', { className: 'error', style: { display: 'none' } });

  const form = h('form', {
    onsubmit: async (e) => {
      e.preventDefault();
      errorBox.style.display = 'none';
      const result = await login(username.value, password.value);
      if (result.success) {
        navigate('/');
      } else {
        errorBox.textContent = result.error || 'Login failed';
        errorBox.style.display = '';
      }
    },
  },
    h('div', { className: 'form-group' }, h('label', null, 'Username:'), username),
    h('div', { className: 'form-group' }, h('label', null, 'Password:'), password),
    h('button', { type: 'submit', className: 'btn' }, 'Login'),
  );

  mount(root, h('div', { className: 'auth-container' },
    h('h2', null, 'Login'),
    errorBox,
    form,
    h('p', null, "Don't have an account? ", h('a', { href: '/register' }, 'Register here')),
  ));
}

export async function renderRegisterPage(root) {
  const username = h('input', { type: 'text', required: true });
  const password = h('input', { type: 'password', required: true, minlength: '3' });
  const errorBox = h('div', { className: 'error', style: { display: 'none' } });

  let timer = null;

  const form = h('form', {
    onsubmit: async (e) => {
      e.preventDefault();
      errorBox.style.display = 'none';
      if (password.value.length < 3) {
        errorBox.textContent = 'Password must be at least 3 characters long';
        errorBox.style.display = '';
        return;
      }
      const result = await register(username.value, password.value);
      if (result.success) {
        mount(root, h('div', { className: 'auth-container' },
          h('h2', null, 'Registration Successful!'),
          h('p', null, 'Redirecting to login page...'),
        ));
        timer = setTimeout(() => navigate('/login'), 2000);
      } else {
        errorBox.textContent = result.error || 'Registration failed';
        errorBox.style.display = '';
      }
    },
  },
    h('div', { className: 'form-group' }, h('label', null, 'Username:'), username),
    h('div', { className: 'form-group' }, h('label', null, 'Password (min 3 characters):'), password),
    h('button', { type: 'submit', className: 'btn' }, 'Register'),
  );

  mount(root, h('div', { className: 'auth-container' },
    h('h2', null, 'Register'),
    errorBox,
    form,
    h('p', null, 'Already have an account? ', h('a', { href: '/login' }, 'Login here')),
  ));

  return () => { if (timer) clearTimeout(timer); };
}

export async function renderSecretPage(root) {
  mount(root, h('div', { className: 'container' }, 'Loading...'));
  try {
    const response = await apiFetch('/secret');
    const data = await response.json();
    if (response.ok) {
      mount(root, h('div', { className: 'container' },
        h('h2', null, 'Secret Page'),
        h('p', null, data.message),
        h('a', { href: '/', className: 'btn' }, 'Back to Home'),
      ));
    } else {
      navigate('/login');
    }
  } catch (error) {
    console.error('Error fetching secret:', error);
    navigate('/login');
  }
}
