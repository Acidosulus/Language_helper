import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';

const ACCEPTED_EXTENSIONS = '.txt,.fb2,.epub';

function BookImport() {
  const apiUrl = process.env.REACT_APP_API_URL;
  const navigate = useNavigate();
  const [file, setFile] = useState(null);
  const [bookName, setBookName] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!file) {
      setError('Выберите файл книги.');
      return;
    }

    setLoading(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      if (bookName.trim()) {
        formData.append('book_name', bookName.trim());
      }

      const response = await fetch(`${apiUrl}/books/import`, {
        method: 'POST',
        credentials: 'include',
        body: formData,
      });

      let data = {};
      try {
        data = await response.json();
      } catch (parseError) {
        data = {};
      }

      if (!response.ok) {
        throw new Error(data.detail || `Ошибка загрузки (${response.status})`);
      }

      navigate(`/books/${data.id_book}/read`);
    } catch (err) {
      console.error('Book import failed:', err);
      setError(err.message || 'Не удалось импортировать книгу.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="container mt-4">
      <h2>Добавить книгу</h2>

      {error && (
        <div className="alert alert-danger" role="alert">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit}>
        <div className="mb-3">
          <label htmlFor="book_name" className="form-label">
            Название книги (необязательно)
          </label>
          <input
            type="text"
            className="form-control"
            id="book_name"
            name="book_name"
            value={bookName}
            onChange={(e) => setBookName(e.target.value)}
            placeholder="Если оставить пустым, возьмём название из файла"
            disabled={loading}
          />
        </div>

        <div className="mb-3">
          <label htmlFor="book_file" className="form-label">
            Файл книги
          </label>
          <input
            type="file"
            className="form-control"
            id="book_file"
            name="file"
            accept={ACCEPTED_EXTENSIONS}
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setError('');
            }}
            disabled={loading}
            required
          />
          <div className="form-text">
            Поддерживаются форматы .txt, .fb2 и .epub, размер до 20 МБ.
          </div>
        </div>

        <div className="mt-4">
          <button
            type="submit"
            className="btn btn-primary me-2"
            disabled={loading || !file}
          >
            {loading ? 'Загружаем…' : 'Загрузить книгу'}
          </button>
          <Link to="/books" className="btn btn-secondary">
            Отмена
          </Link>
        </div>
      </form>
    </div>
  );
}

export default BookImport;
