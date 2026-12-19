import React, { useState, useEffect, useRef, createContext, useContext } from 'react';
import { 
  BrowserRouter as Router, 
  Routes, 
  Route, 
  Navigate, 
  useNavigate, 
  Link,
  NavLink 
} from 'react-router-dom';
import { Nav, Navbar, Container, NavDropdown } from 'react-bootstrap';
import { FaBook, FaList, FaGraduationCap, FaHome } from 'react-icons/fa';
import './App.css';
import 'bootstrap/dist/css/bootstrap.min.css';
import SearchBar from './components/SearchBar';
import PhrasesList from './components/PhrasesList';
import PhraseDetail from './components/PhraseDetail';
import LearnPhrases from './components/LearnPhrases';
import SyllablesList from './components/SyllablesList';
import SyllableDetail from './components/SyllableDetail';
import SyllableForm from './components/SyllableForm';
import LearnSyllables from './components/LearnSyllables';
import BooksList from './components/BooksList';
import BookImport from './components/BookImport';
import BookDetails from './components/BookDetails';
import BookReader from './components/BookReader';
import AccountSettings from './components/AccountSettings';
import TrainingHome from './components/TrainingHome';
import MorphologyTraining from './components/MorphologyTraining';
import TrainingAdmin from './components/TrainingAdmin';

// Create auth context
export const AuthContext = createContext();

export function useAuth() {
  return useContext(AuthContext);
}

function App() {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const apiUrl = process.env.REACT_APP_API_URL;

  useEffect(() => {
    // Check if user is logged in on initial load
    const checkAuth = async () => {
      try {
        const response = await fetch(`${apiUrl}/me`, {
          credentials: 'include',
        });
        const data = await response.json();
        if (data.authenticated) {
          setUser({
            username: data.user,
            email: data.email,
            is_admin: !!data.is_admin,
          });
        }
      } catch (error) {
        console.error('Auth check failed:', error);
      } finally {
        setLoading(false);
      }
    };

    checkAuth();
  }, []);

  const login = async (username, password) => {
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);

    try {
      const response = await fetch(`${apiUrl}/login`, {
        method: 'POST',
        credentials: 'include',
        body: formData,
      });
      const data = await response.json();
      if (response.ok) {
        setUser({
          username: data.user,
          is_admin: !!data.is_admin,
        });
        return { success: true };
      } else {
        return { success: false, error: data.detail || 'Login failed' };
      }
    } catch (error) {
      console.error('Login error:', error);
      return { success: false, error: 'Network error' };
    }
  };

  const register = async (username, password) => {
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);

    try {
      const response = await fetch(`${apiUrl}/register`, {
        method: 'POST',
        credentials: 'include',
        body: formData,
      });
      const data = await response.json();
      if (response.ok) {
        return { success: true };
      } else {
        return { success: false, error: data.detail || 'Registration failed' };
      }
    } catch (error) {
      console.error('Registration error:', error);
      return { success: false, error: 'Network error' };
    }
  };

  const logout = async () => {
    try {
      await fetch(`${apiUrl}/logout`, {
        method: 'POST',
        credentials: 'include',
      });
      setUser(null);
      return { success: true };
    } catch (error) {
      console.error('Logout error:', error);
      return { success: false, error: 'Logout failed' };
    }
  };

  if (loading) {
    return <div>Loading...</div>;
  }

  return (
    <AuthContext.Provider value={{ user, login, register, logout }}>
      <Router>
        <div className="app">
          <nav className="navbar">
            <div className="nav-left">
              <h1><Link to="/" className="brand-button">Language Helper</Link></h1>
              {user && (
                <div className="nav-actions-left">
                  <Link to="/phrases" className="nav-link">Phrases</Link>
                  <Link to="/syllables" className="nav-link">Words</Link>
                  <Link to="/books" className="nav-link">Books</Link>
                  <Link to="/training" className="nav-link">Тренировки</Link>
                </div>
              )}
            </div>
            <div className="nav-links">
              {user ? (
                <>
                  <Link
                    to="/settings"
                    className="nav-link"
                    title="Настройки"
                  >
                    {user.username}
                  </Link>
                  <button onClick={logout} className="nav-button">Logout</button>
                </>
              ) : (
                <>
                  <a href="/login">Login</a>
                  <a href="/register">Register</a>
                </>
              )}
            </div>
          </nav>

          <main>
            <Routes>
              <Route path="/" element={<Home />} />
              <Route
                path="/login"
                element={user ? <Navigate to="/" /> : <Login />}
              />
              <Route
                path="/register"
                element={user ? <Navigate to="/" /> : <Register />}
              />
              <Route
                path="/secret"
                element={user ? <SecretPage /> : <Navigate to="/login" />}
              />
              <Route
                path="/phrases"
                element={user ? <PhrasesList /> : <Navigate to="/login" />}
              />
              <Route
                path="/phrases/learn"
                element={user ? <LearnPhrases /> : <Navigate to="/login" />}
              />
              <Route
                path="/phrases/:id_phrase"
                element={user ? <PhraseDetail /> : <Navigate to="/login" />}
              />
              {/* Syllables Routes */}
              <Route
                path="/syllables"
                element={user ? <SyllablesList /> : <Navigate to="/login" />}
              />
              <Route
                path="/syllables/new"
                element={user ? <SyllableForm /> : <Navigate to="/login" />}
              />
              <Route
                path="/syllables/:id"
                element={user ? <SyllableDetail /> : <Navigate to="/login" />}
              />
              <Route
                path="/syllables/:id/edit"
                element={user ? <SyllableForm /> : <Navigate to="/login" />}
              />
              <Route
                path="/syllables/learn"
                element={user ? <LearnSyllables /> : <Navigate to="/login" />}
              />
              {/* Books Routes */}
              <Route
                path="/books"
                element={user ? <BooksList /> : <Navigate to="/login" />}
              />
              <Route
                path="/books/add"
                element={user ? <BookImport /> : <Navigate to="/login" />}
              />
              <Route
                path="/books/:id_book"
                element={user ? <BookDetails /> : <Navigate to="/login" />}
              />
              <Route
                path="/books/:id_book/read"
                element={user ? <BookReader /> : <Navigate to="/login" />}
              />
              <Route
                path="/settings"
                element={user ? <AccountSettings /> : <Navigate to="/login" />}
              />
              <Route
                path="/training"
                element={user ? <TrainingHome /> : <Navigate to="/login" />}
              />
              <Route
                path="/training/morphology"
                element={
                  user ? <MorphologyTraining /> : <Navigate to="/login" />
                }
              />
              <Route
                path="/training/admin"
                element={
                  user ? <TrainingAdmin /> : <Navigate to="/login" />
                }
              />
            </Routes>
          </main>
        </div>
      </Router>
    </AuthContext.Provider>
  );
}

function Home() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [editMode, setEditMode] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [formRowId, setFormRowId] = useState(null);
  const [formTileIndex, setFormTileIndex] = useState(1);
  const [formValues, setFormValues] = useState({
    tile_id: null,
    name: '',
    hyperlink: '',
    onclick: '',
    icon: '',
    color: '#222',
  });
  const [iconFile, setIconFile] = useState(null);
  // Persisted zoom for start page grid only
  const [gridScale, setGridScale] = useState(() => {
    const saved = localStorage.getItem('startGridScale');
    const val = parseFloat(saved);
    return Number.isFinite(val) && val > 0 ? val : 1;
  });
  const innerRef = useRef(null);
  const [gridHeight, setGridHeight] = useState(0);

  useEffect(() => {
    try {
      localStorage.setItem('startGridScale', String(gridScale));
    } catch (e) {
      // ignore storage errors
    }
  }, [gridScale]);

  const changeScale = (delta) => {
    setGridScale((prev) => {
      const next = Math.min(2.5, Math.max(0.1, Math.round((prev + delta) * 10) / 10));
      return next;
    });
  };

  // Measure inner grid height and reserve scaled space so container height matches visually scaled content
  useEffect(() => {
    const measure = () => {
      const el = innerRef.current;
      if (!el) return;
      const h = el.offsetHeight || 0;
      setGridHeight(h * gridScale);
    };
    // measure on mount, on scale change, and after data loads
    const id = requestAnimationFrame(measure);
    window.addEventListener('resize', measure);
    return () => {
      cancelAnimationFrame(id);
      window.removeEventListener('resize', measure);
    };
  }, [gridScale, data]);

  useEffect(() => {
    const load = async () => {
      setError('');
      try {
        const resp = await fetch(`${process.env.REACT_APP_API_URL}/start_page`, {
          credentials: 'include',
        });
        if (!resp.ok) {
          const text = await resp.text();
          throw new Error(text || `Failed to load start page: ${resp.status}`);
        }
        const json = await resp.json();
        setData(json);
      } catch (e) {
        console.error(e);
        setError('Не удалось загрузить стартовую страницу. Войдите в систему и попробуйте снова.');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const refreshStartPage = async () => {
    try {
      const resp = await fetch(`${process.env.REACT_APP_API_URL}/start_page`, { credentials: 'include' });
      if (resp.ok) {
        const json = await resp.json();
        setData(json);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const openCreateForm = (rowId, index) => {
    setFormRowId(rowId);
    setFormTileIndex(index || 1);
    setFormValues({ tile_id: null, name: '', hyperlink: '', onclick: '', icon: '', color: '#222' });
    setIconFile(null);
    setShowForm(true);
  };

  const openEditForm = (rowId, index, tile) => {
    setFormRowId(rowId);
    setFormTileIndex(index || Number(tile.tile_index) || 1);
    setFormValues({
      tile_id: Number(tile.tile_id),
      name: tile.name || '',
      hyperlink: tile.hyperlink || '',
      onclick: tile.onclick || '',
      icon: tile.icon || '',
      color: tile.color || '#222',
    });
    setIconFile(null);
    setShowForm(true);
  };

  const closeForm = () => setShowForm(false);

  const submitForm = async (e) => {
    e.preventDefault();
    const api = process.env.REACT_APP_API_URL;
    try {
      // 1) Upload icon if selected
      let uploadedIconName = formValues.icon;
      if (iconFile) {
        const fd = new FormData();
        fd.append('file', iconFile);
        fd.append('filename', iconFile.name);
        const up = await fetch(`${api}/icons/upload`, { method: 'POST', credentials: 'include', body: fd });
        if (!up.ok) throw new Error(await up.text());
        const upres = await up.json();
        uploadedIconName = upres.filename || iconFile.name;
      }

      if (formValues.tile_id) {
        const resp = await fetch(`${api}/tiles`, {
          method: 'PUT',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            tile_id: formValues.tile_id,
            name: formValues.name,
            hyperlink: formValues.hyperlink,
            onclick: formValues.onclick,
            icon: uploadedIconName,
            color: formValues.color,
          }),
        });
        if (!resp.ok) throw new Error(await resp.text());
        await fetch(`${api}/tiles/order`, {
          method: 'POST',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ row_id: formRowId, tile_id: formValues.tile_id, tile_index: formTileIndex }),
        });
      } else {
        const resp = await fetch(`${api}/tiles`, {
          method: 'POST',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            row_id: formRowId,
            tile_index: formTileIndex,
            name: formValues.name,
            hyperlink: formValues.hyperlink,
            onclick: formValues.onclick,
            icon: uploadedIconName,
            color: formValues.color,
          }),
        });
        if (!resp.ok) throw new Error(await resp.text());
      }
      setShowForm(false);
      await refreshStartPage();
    } catch (err) {
      console.error('Save tile failed', err);
      alert('Ошибка сохранения плитки');
    }
  };

  const deleteTile = async (tileId) => {
    if (!window.confirm('Удалить плитку?')) return;
    try {
      const api = process.env.REACT_APP_API_URL;
      const resp = await fetch(`${api}/tiles/${tileId}`, { method: 'DELETE', credentials: 'include' });
      if (!resp.ok) throw new Error(await resp.text());
      await refreshStartPage();
    } catch (e) {
      console.error(e);
      alert('Ошибка удаления плитки');
    }
  };

  const addRow = async () => {
    const name = prompt('Название ряда:', 'Новый ряд');
    if (!name) return;
    try {
      const api = process.env.REACT_APP_API_URL;
      const resp = await fetch(`${api}/rows`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ row_name: name, row_type: 0, row_index: 0, page_id: 1 })
      });
      if (!resp.ok) throw new Error(await resp.text());
      await refreshStartPage();
    } catch (e) {
      console.error(e);
      alert('Не удалось добавить ряд');
    }
  };

  const removeRow = async (rowId) => {
    if (!window.confirm('Удалить ряд и все его плитки?')) return;
    try {
      const api = process.env.REACT_APP_API_URL;
      const resp = await fetch(`${api}/rows/${rowId}`, { method: 'DELETE', credentials: 'include' });
      if (!resp.ok) throw new Error(await resp.text());
      await refreshStartPage();
    } catch (e) {
      console.error(e);
      alert('Не удалось удалить ряд');
    }
  };

  if (loading) return <div className="loading">Загрузка...</div>;

  if (error) {
    return (
      <div className="container">
        <h2>Стартовая страница</h2>
        <div className="error">{error}</div>
        {!user && (
          <p className="text-muted">Похоже, вы не авторизованы. Пожалуйста, выполните вход.</p>
        )}
      </div>
    );
  }

  const rows = (data?.rows || []).slice().sort((a, b) => Number(a.row_index) - Number(b.row_index));
  // Determine a global number of columns so all rows have identical tile sizes
  const globalCols = rows.reduce((max, row) => {
    const tilesSorted = (row.tiles || []).slice();
    const rowMax = tilesSorted.length
      ? Math.max(...tilesSorted.map((t) => Number(t.tile_index) || 0))
      : 0;
    return Math.max(max, rowMax);
  }, 1);

  return (
    <div className="container home-container">
      {/* Search Bar Section */}
      <div className="home-top">
        <SearchBar />
      </div>
      
      <div className="start-grid" style={{ ['--cols']: globalCols, ['--gap']: '8px' }}>
        <div className="start-grid-toolbar">
          {/* Controls moved to bottom action bar */}
        </div>
        <div className="start-grid-sizer" style={{ height: `${gridHeight}px` }} />
        <div
          className="start-grid-inner"
          ref={innerRef}
          style={{
            transform: `scale(${gridScale})`,
            transformOrigin: 'top left',
            width: '100%',
            pointerEvents: showForm ? 'none' : 'auto'
          }}
        >
        {rows.map((row) => {
          const tilesSorted = (row.tiles || []).slice().sort((a, b) => Number(a.tile_index) - Number(b.tile_index));
          const mapByIndex = new Map(tilesSorted.map((t) => [Number(t.tile_index), t]));

          return (
            <div className="start-row" key={row.row_id}
              onDragOver={(e) => { if (editMode) { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; } }}
              onDrop={(e) => {
                if (!editMode) return;
                try {
                  const payload = JSON.parse(e.dataTransfer.getData('text/plain'));
                  if (!payload || !payload.tile_id) return;
                  const targetIndex = Number(e.target?.dataset?.tileIndex) || 1;
                  fetch(`${process.env.REACT_APP_API_URL}/tiles/order`, {
                    method: 'POST',
                    credentials: 'include',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ row_id: Number(row.row_id), tile_id: Number(payload.tile_id), tile_index: targetIndex })
                  }).then(() => refreshStartPage()).catch(console.error);
                } catch (_) {}
              }}
            >
              {/* Row action is moved to the right side outside tiles to avoid overlap */}
              {editMode && (
                <div className="row-actions">
                  <button className="tile-action delete" title="Удалить ряд" onClick={() => removeRow(Number(row.row_id))}>Удалить ряд</button>
                </div>
              )}
              {(() => {
                const gap = 8;
                const styleVars = {
                  ['--cols']: globalCols,
                  ['--gap']: `${gap}px`,
                  ['--tile-size']: `calc((100% - ${(globalCols - 1) * gap}px) / ${globalCols})`,
                };
                return (
                  <div className="tiles" role="list" style={styleVars}>
                    {Array.from({ length: globalCols }, (_, i) => i + 1).map((idx) => {
                      const tile = mapByIndex.get(idx);
                      if (!tile) {
                        return (
                          <div key={`${row.row_id}-${idx}`} className="tile placeholder" aria-hidden="true" data-tile-index={idx}
                            onDragOver={(e) => { if (editMode) { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; } }}
                            onDrop={(e) => {
                              if (!editMode) return;
                              try {
                                const payload = JSON.parse(e.dataTransfer.getData('text/plain'));
                                if (!payload || !payload.tile_id) return;
                                fetch(`${process.env.REACT_APP_API_URL}/tiles/order`, {
                                  method: 'POST',
                                  credentials: 'include',
                                  headers: { 'Content-Type': 'application/json' },
                                  body: JSON.stringify({ row_id: Number(row.row_id), tile_id: Number(payload.tile_id), tile_index: idx })
                                }).then(() => refreshStartPage()).catch(console.error);
                              } catch (_) {}
                            }}
                          >
                            {editMode && (
                              <button
                                type="button"
                                className="tile-action add"
                                title="Добавить плитку"
                                onClick={() => openCreateForm(Number(row.row_id), idx)}
                              >+
                              </button>
                            )}
                          </div>
                        );
                      }
                      const iconSrc = `${process.env.REACT_APP_API_URL}/tile_icon?file_name=${encodeURIComponent(tile.icon)}`;
                      return (
                        <div key={tile.tile_id} className="tile" style={{ backgroundColor: tile.color || '#222' }} title={tile.name} role="listitem" draggable={editMode}
                          onDragStart={(e) => {
                            if (!editMode) return;
                            e.dataTransfer.setData('text/plain', JSON.stringify({ tile_id: Number(tile.tile_id) }));
                            e.dataTransfer.effectAllowed = 'move';
                          }}
                          data-tile-index={idx}
                        >
                          <a
                            href={tile.hyperlink}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="tile-link"
                            aria-label={tile.name}
                          >
                            <div className="tile-img-wrap">
                              <img
                                src={iconSrc}
                                alt={tile.name}
                                onError={() => { /* ignore */ }}
                              />
                            </div>
                          </a>
                          {editMode && (
                            <div className="tile-actions">
                              <button className="tile-action edit" title="Изменить" onClick={() => openEditForm(Number(row.row_id), idx, tile)}>✎</button>
                              <button className="tile-action delete" title="Удалить" onClick={() => deleteTile(Number(tile.tile_id))}>✕</button>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })()}
              
            </div>
          );
        })}
        </div>
        <div className="grid-zoom-controls" role="group" aria-label="Масштаб сетки">
          <button
            type="button"
            className="zoom-btn"
            onClick={() => changeScale(-0.1)}
            title="Уменьшить масштаб"
          >
            −
          </button>
          <span className="zoom-label" aria-live="polite">{Math.round(gridScale * 100)}%</span>
          <button
            type="button"
            className="zoom-btn"
            onClick={() => changeScale(+0.1)}
            title="Увеличить масштаб"
          >
            +
          </button>
        </div>
        {/* Bottom action bar for start grid controls (placed relative to grid) */}
        {user && (
          <div className="start-grid-bottombar" role="toolbar" aria-label="Действия стартовой страницы">
            <div className="bar-inner">
              {!editMode && (
                <button className="nav-button" onClick={() => setEditMode(true)}>Редактировать плитки</button>
              )}
              {editMode && (
                <>
                  <button className="nav-button" onClick={addRow}>Добавить ряд</button>
                  <button className="nav-button secondary" onClick={() => setEditMode(false)}>Отменить</button>
                </>
              )}
            </div>
          </div>
        )}
      </div>
      {showForm && (
        <div className="lh-modal-backdrop" onClick={closeForm}>
          <div className="lh-modal" onClick={(e) => e.stopPropagation()}>
            <h3>{formValues.tile_id ? 'Изменить плитку' : 'Добавить плитку'}</h3>
            <form onSubmit={submitForm} className="tile-form">
              <label>
                Заголовок
                <input type="text" value={formValues.name} onChange={(e) => setFormValues(v => ({ ...v, name: e.target.value }))} required />
              </label>
              <label>
                Ссылка
                <input type="url" value={formValues.hyperlink} onChange={(e) => setFormValues(v => ({ ...v, hyperlink: e.target.value }))} />
              </label>
              <label>
                OnClick (JS)
                <input type="text" value={formValues.onclick} onChange={(e) => setFormValues(v => ({ ...v, onclick: e.target.value }))} />
              </label>
              <label>
                Имя иконки (filename)
                <input type="text" value={formValues.icon} onChange={(e) => setFormValues(v => ({ ...v, icon: e.target.value }))} placeholder="example.png" />
              </label>
              <label>
                Загрузить иконку
                <input type="file" accept="image/*" onChange={(e) => setIconFile(e.target.files && e.target.files[0] ? e.target.files[0] : null)} />
              </label>
              <label>
                Цвет плитки
                <input type="color" value={formValues.color} onChange={(e) => setFormValues(v => ({ ...v, color: e.target.value }))} />
              </label>
              <label>
                Позиция в ряду
                <input type="number" min="1" value={formTileIndex} onChange={(e) => setFormTileIndex(Number(e.target.value) || 1)} />
              </label>
              <div className="modal-actions">
                <button type="button" onClick={closeForm}>Отмена</button>
                <button type="submit" className="nav-button">Сохранить</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const { login } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    const result = await login(username, password);
    if (result.success) {
      navigate('/');
    } else {
      setError(result.error || 'Login failed');
    }
  };

  return (
    <div className="auth-container">
      <h2>Login</h2>
      {error && <div className="error">{error}</div>}
      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label>Username:</label>
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
        </div>
        <div className="form-group">
          <label>Password:</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>
        <button type="submit" className="btn">Login</button>
      </form>
      <p>Don't have an account? <a href="/register">Register here</a></p>
    </div>
  );
}

function Register() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const { register } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (password.length < 3) {
      setError('Password must be at least 3 characters long');
      return;
    }

    const result = await register(username, password);
    if (result.success) {
      setSuccess(true);
      setTimeout(() => {
        navigate('/login');
      }, 2000);
    } else {
      setError(result.error || 'Registration failed');
    }
  };

  if (success) {
    return (
      <div className="auth-container">
        <h2>Registration Successful!</h2>
        <p>Redirecting to login page...</p>
      </div>
    );
  }

  return (
    <div className="auth-container">
      <h2>Register</h2>
      {error && <div className="error">{error}</div>}
      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label>Username:</label>
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
        </div>
        <div className="form-group">
          <label>Password (min 3 characters):</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={3}
          />
        </div>
        <button type="submit" className="btn">Register</button>
      </form>
      <p>Already have an account? <a href="/login">Login here</a></p>
    </div>
  );
}

function SecretPage() {
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const { user } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    const fetchSecret = async () => {
      try {
        const response = await fetch(process.env.REACT_APP_API_URL+'/secret', {
          credentials: 'include',
        });
        const data = await response.json();
        if (response.ok) {
          setMessage(data.message);
        } else {
          navigate('/login');
        }
      } catch (error) {
        console.error('Error fetching secret:', error);
        navigate('/login');
      } finally {
        setLoading(false);
      }
    };

    fetchSecret();
  }, [navigate]);

  if (loading) {
    return <div>Loading...</div>;
  }

  return (
    <div className="container">
      <h2>Secret Page</h2>
      <p>{message}</p>
      <a href="/" className="btn">Back to Home</a>
    </div>
  );
}

export default App;
