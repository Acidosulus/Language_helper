import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../App';

function BooksList() {
  const [books, setBooks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [lastBook, setLastBook] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const apiUrl = process.env.REACT_APP_API_URL;
  const { user } = useAuth();

  useEffect(() => {
    const fetchBooks = async () => {
      try {
        const response = await fetch(`${apiUrl}/books`, {
          credentials: 'include',
        });
        
        if (!response.ok) {
          throw new Error('Failed to fetch books');
        }
        
        const data = await response.json();
        setBooks(data);
      } catch (err) {
        console.error('Error fetching books:', err);
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchBooks();
  }, [apiUrl]);

  useEffect(() => {
    const fetchLastBook = async () => {
      try {
        const response = await fetch(`${apiUrl}/book/last`, {
          credentials: 'include',
        });

        if (!response.ok) {
          // Silently ignore if no last book or unauthorized
          return;
        }

        const data = await response.json();
        setLastBook(data);
      } catch (err) {
        // Do not block the page if last book cannot be fetched
        console.warn('Unable to fetch last opened book:', err);
      }
    };

    if (user) {
      fetchLastBook();
    }
  }, [apiUrl, user]);

  const handleDelete = async (book) => {
    const confirmed = window.confirm(
      `Удалить книгу «${book.book_name}»? Это действие необратимо.`
    );
    if (!confirmed) return;

    setActionError(null);
    setDeletingId(book.id_book);
    try {
      const response = await fetch(`${apiUrl}/books/${book.id_book}`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (!response.ok) {
        let detail = `Ошибка удаления (${response.status})`;
        try {
          const data = await response.json();
          if (data.detail) detail = data.detail;
        } catch (parseError) {
          // ignore non-JSON error body
        }
        throw new Error(detail);
      }
      setBooks((prev) =>
        prev.filter((item) => item.id_book !== book.id_book)
      );
      setLastBook((prev) =>
        prev && prev.id_book === book.id_book ? null : prev
      );
    } catch (err) {
      console.error('Error deleting book:', err);
      setActionError(err.message || 'Не удалось удалить книгу.');
    } finally {
      setDeletingId(null);
    }
  };

  if (loading) {
    return (
      <div className="container mt-5 text-center">
        <div className="spinner-border text-primary" role="status">
          <span className="visually-hidden">Loading...</span>
        </div>
        <p className="mt-2">Loading books...</p>
      </div>
    );
  }

  if (error) {
    return <div className="container mt-4 alert alert-danger">Error: {error}</div>;
  }

  return (
    <div className="container mt-4">
      <h2>Books</h2>
      {user && (
        <div className="mb-3">
          {lastBook && (
            <Link
              to={`/books/${lastBook.id_book}/read`}
              className="btn btn-success me-2"
            >
              {`Read: ${lastBook.book_name}`}
            </Link>
          )}
          <Link to="/books/add" className="btn btn-primary">
            Add New Book
          </Link>
        </div>
      )}

      {actionError && (
        <div className="alert alert-danger" role="alert">
          {actionError}
        </div>
      )}

      <div className="list-group">
        {books.map((book) => (
          <div key={book.id_book} className="list-group-item">
            <div className="d-flex justify-content-between align-items-center">
              <div>
                <h5 className="mb-1">{book.book_name}</h5>
                <small className="text-muted">
                  Added on: {new Date(book.dt).toLocaleDateString()}
                </small>
                <div>
                  <small className="text-muted">
                    Paragraphs: {book.Min_Paragraph_Number} - {book.Max_Paragraph_Number}
                  </small>
                </div>
              </div>
              <div className="d-flex gap-2">
                <Link 
                  to={`/books/${book.id_book}`} 
                  className="btn btn-sm btn-outline-secondary"
                >
                  View Details
                </Link>
                <Link 
                  to={`/books/${book.id_book}/read`} 
                  className="btn btn-sm btn-success"
                >
                  Читать
                </Link>
                <button
                  type="button"
                  className="btn btn-sm btn-outline-danger"
                  onClick={() => handleDelete(book)}
                  disabled={deletingId === book.id_book}
                >
                  {deletingId === book.id_book ? 'Удаляем…' : 'Удалить'}
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export default BooksList;
