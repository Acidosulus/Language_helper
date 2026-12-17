import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../App';
import { renderMorphemes } from './morphologyTypes';

function formatDate(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('ru-RU');
}

function TrainingAdmin() {
  const apiUrl = process.env.REACT_APP_API_URL;
  const { user } = useAuth();

  const [days, setDays] = useState(30);
  const [summary, setSummary] = useState(null);
  const [selectedUserId, setSelectedUserId] = useState(null);
  const [attempts, setAttempts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [attemptsLoading, setAttemptsLoading] = useState(false);
  const [error, setError] = useState('');

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(
        `${apiUrl}/admin/training/summary?days=${days}`,
        { credentials: 'include' }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      setSummary(data);
    } catch (e) {
      console.error('Failed to load training summary', e);
      setError(e.message || 'Не удалось загрузить статистику.');
    } finally {
      setLoading(false);
    }
  }, [apiUrl, days]);

  const loadAttempts = useCallback(async () => {
    if (!selectedUserId) {
      setAttempts([]);
      return;
    }
    setAttemptsLoading(true);
    try {
      const res = await fetch(
        `${apiUrl}/admin/training/attempts?days=${days}&user_id=${selectedUserId}`,
        { credentials: 'include' }
      );
      const data = await res.json().catch(() => []);
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      setAttempts(data);
    } catch (e) {
      console.error('Failed to load attempts', e);
      setError(e.message || 'Не удалось загрузить ответы.');
    } finally {
      setAttemptsLoading(false);
    }
  }, [apiUrl, days, selectedUserId]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  useEffect(() => {
    loadAttempts();
  }, [loadAttempts]);

  if (!user?.is_admin) {
    return (
      <div className="container training-page">
        <h2>Администрирование тренировок</h2>
        <div className="error">Доступ только для администратора.</div>
        <Link to="/training" className="nav-link">
          ← К тренировкам
        </Link>
      </div>
    );
  }

  const users = summary?.users || [];
  const selectedUser = users.find(
    (item) => item.user_id === selectedUserId
  );

  return (
    <div className="container training-page">
      <div className="training-header">
        <h2>Администрирование тренировок</h2>
        <Link to="/training" className="nav-link">
          ← К тренировкам
        </Link>
      </div>

      <div className="settings-section">
        <div className="usage-toolbar">
          <span>Период:</span>
          {[7, 30, 90].map((value) => (
            <button
              key={value}
              type="button"
              className={`nav-button small ${days === value ? '' : 'secondary'}`}
              onClick={() => setDays(value)}
            >
              {value} дн.
            </button>
          ))}
          {loading && <span className="settings-hint">Загрузка…</span>}
        </div>

        {error && <div className="error">{error}</div>}

        {!loading && users.length === 0 && (
          <p className="settings-hint">
            За выбранный период никто не проходил тренировки.
          </p>
        )}

        {users.length > 0 && (
          <>
            <h4 className="settings-subtitle">Пользователи</h4>
            <div className="table-responsive">
              <table className="table table-sm usage-table">
                <thead>
                  <tr>
                    <th>Пользователь</th>
                    <th>Ответов</th>
                    <th>Средний %</th>
                    <th>Средняя оценка</th>
                    <th>Сумма оценок</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((item) => (
                    <tr
                      key={item.user_id}
                      className={`training-user-row${
                        item.user_id === selectedUserId ? ' selected' : ''
                      }`}
                      onClick={() => setSelectedUserId(item.user_id)}
                    >
                      <td>{item.username}</td>
                      <td>{item.total_attempts}</td>
                      <td>{item.avg_percent}%</td>
                      <td>{item.avg_grade}</td>
                      <td>{item.grade_sum}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {!selectedUser && (
              <p className="settings-hint">
                Выберите пользователя в таблице, чтобы увидеть статистику по
                дням и список выполненных заданий.
              </p>
            )}

            {selectedUser && (
              <>
                <h4 className="settings-subtitle">
                  Статистика по дням — {selectedUser.username}
                </h4>
                <div className="table-responsive">
                  <table className="table table-sm usage-table">
                    <thead>
                      <tr>
                        <th>Дата</th>
                        <th>Ответов</th>
                        <th>Средний %</th>
                        <th>Средняя оценка</th>
                        <th>Сумма оценок</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selectedUser.daily.map((day) => (
                        <tr key={day.date}>
                          <td>{day.date}</td>
                          <td>{day.count}</td>
                          <td>{day.avg_percent}%</td>
                          <td>{day.avg_grade}</td>
                          <td>{day.grade_sum}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <h4 className="settings-subtitle">
                  Выполненные задания — {selectedUser.username}
                </h4>
                {attemptsLoading ? (
                  <p className="settings-hint">Загрузка…</p>
                ) : attempts.length === 0 ? (
                  <p className="settings-hint">Ответов нет.</p>
                ) : (
                  <div className="table-responsive">
                    <table className="table table-sm usage-table">
                      <thead>
                        <tr>
                          <th>Дата</th>
                          <th>Слово</th>
                          <th>Ответ пользователя</th>
                          <th>Верный разбор</th>
                          <th>%</th>
                          <th>Оценка</th>
                          <th>Комментарий</th>
                        </tr>
                      </thead>
                      <tbody>
                        {attempts.map((attempt) => (
                          <tr key={attempt.id}>
                            <td>{formatDate(attempt.created_at)}</td>
                            <td>
                              <strong>{attempt.word}</strong>
                            </td>
                            <td>{renderMorphemes(attempt.user_answer)}</td>
                            <td>{renderMorphemes(attempt.correct_answer)}</td>
                            <td>{attempt.percent}%</td>
                            <td>{attempt.grade}</td>
                            <td>{attempt.feedback || '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}

export default TrainingAdmin;
