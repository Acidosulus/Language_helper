import { h, mount } from '../core/dom.js';
import { apiFetch } from '../core/api.js';
import { getUser } from '../core/auth.js';
import { renderMorphemes } from '../components/morphology-types.js';

function formatDate(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('ru-RU');
}

export async function renderTrainingAdminPage(root) {
  const user = getUser();
  const state = { days: 30, summary: null, selectedUserId: null, attempts: [], loading: true, attemptsLoading: false, error: '' };
  const host = h('div', { className: 'container training-page' });
  root.appendChild(host);

  if (!user || !user.is_admin) {
    mount(host,
      h('h2', null, 'Администрирование тренировок'),
      h('div', { className: 'error' }, 'Доступ только для администратора.'),
      h('a', { href: '/training', className: 'nav-link' }, '← К тренировкам'),
    );
    return;
  }

  async function loadSummary() {
    state.loading = true; state.error = ''; render();
    try {
      const res = await apiFetch(`/admin/training/summary?days=${state.days}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.summary = data;
    } catch (e) {
      console.error('Failed to load training summary', e);
      state.error = e.message || 'Не удалось загрузить статистику.';
    } finally {
      state.loading = false; render();
    }
  }

  async function loadAttempts() {
    if (!state.selectedUserId) { state.attempts = []; render(); return; }
    state.attemptsLoading = true; render();
    try {
      const res = await apiFetch(`/admin/training/attempts?days=${state.days}&user_id=${state.selectedUserId}`);
      const data = await res.json().catch(() => []);
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      state.attempts = data;
    } catch (e) {
      console.error('Failed to load attempts', e);
      state.error = e.message || 'Не удалось загрузить ответы.';
    } finally {
      state.attemptsLoading = false; render();
    }
  }

  function render() {
    const users = state.summary?.users || [];
    const selectedUser = users.find((item) => item.user_id === state.selectedUserId);
    const table = (headers, rows) => h('div', { className: 'table-responsive' },
      h('table', { className: 'table table-sm usage-table' },
        h('thead', null, h('tr', null, headers.map((t) => h('th', null, t)))),
        h('tbody', null, rows),
      ),
    );

    const content = [
      h('div', { className: 'usage-toolbar' },
        h('span', null, 'Период:'),
        [7, 30, 90].map((value) => h('button', {
          type: 'button',
          className: `nav-button small ${state.days === value ? '' : 'secondary'}`,
          onclick: () => { state.days = value; state.selectedUserId = null; state.attempts = []; loadSummary(); },
        }, `${value} дн.`)),
        state.loading ? h('span', { className: 'settings-hint' }, 'Загрузка…') : null,
      ),
      state.error ? h('div', { className: 'error' }, state.error) : null,
    ];

    if (!state.loading && users.length === 0) {
      content.push(h('p', { className: 'settings-hint' }, 'За выбранный период никто не проходил тренировки.'));
    }
    if (users.length > 0) {
      content.push(
        h('h4', { className: 'settings-subtitle' }, 'Пользователи'),
        table(['Пользователь', 'Ответов', 'Средний %', 'Средняя оценка', 'Сумма оценок'],
          users.map((item) => h('tr', {
            className: `training-user-row${item.user_id === state.selectedUserId ? ' selected' : ''}`,
            onclick: () => {
              state.selectedUserId = item.user_id;
              loadAttempts();
            },
          },
            h('td', null, item.username),
            h('td', null, item.total_attempts),
            h('td', null, `${item.avg_percent}%`),
            h('td', null, item.avg_grade),
            h('td', null, item.grade_sum),
          ))),
      );
      if (!selectedUser) {
        content.push(h('p', { className: 'settings-hint' }, 'Выберите пользователя в таблице, чтобы увидеть статистику по дням и список выполненных заданий.'));
      } else {
        content.push(
          h('h4', { className: 'settings-subtitle' }, `Статистика по дням — ${selectedUser.username}`),
          table(['Дата', 'Ответов', 'Средний %', 'Средняя оценка', 'Сумма оценок'],
            (selectedUser.daily || []).map((day) => h('tr', null,
              h('td', null, day.date), h('td', null, day.count), h('td', null, `${day.avg_percent}%`),
              h('td', null, day.avg_grade), h('td', null, day.grade_sum),
            ))),
          h('h4', { className: 'settings-subtitle' }, `Выполненные задания — ${selectedUser.username}`),
        );
        if (state.attemptsLoading) content.push(h('p', { className: 'settings-hint' }, 'Загрузка…'));
        else if (!state.attempts.length) content.push(h('p', { className: 'settings-hint' }, 'Ответов нет.'));
        else content.push(table(['Дата', 'Слово', 'Ответ пользователя', 'Верный разбор', '%', 'Оценка', 'Комментарий'],
          state.attempts.map((attempt) => h('tr', null,
            h('td', null, formatDate(attempt.created_at)),
            h('td', null, h('strong', null, attempt.word)),
            h('td', null, renderMorphemes(attempt.user_answer)),
            h('td', null, renderMorphemes(attempt.correct_answer)),
            h('td', null, `${attempt.percent}%`),
            h('td', null, attempt.grade),
            h('td', null, attempt.feedback || '—'),
          ))));
      }
    }

    mount(host,
      h('div', { className: 'training-header' },
        h('h2', null, 'Администрирование тренировок'),
        h('a', { href: '/training', className: 'nav-link' }, '← К тренировкам'),
      ),
      h('div', { className: 'settings-section' }, content),
    );
  }

  render();
  await loadSummary();
}
