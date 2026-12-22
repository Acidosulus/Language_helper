import { h, mount } from './core/dom.js';
import { checkAuth, getUser, subscribe, logout } from './core/auth.js';
import { setupRouter, navigate } from './core/router.js';
import { renderHomePage, renderLoginPage, renderRegisterPage, renderSecretPage } from './pages/home.js';
import { renderPhrasesListPage } from './pages/phrases-list.js';
import { renderPhraseDetailPage } from './pages/phrase-detail.js';
import { renderLearnPhrasesPage } from './pages/learn-phrases.js';
import { renderSyllablesListPage } from './pages/syllables-list.js';
import { renderSyllableDetailPage } from './pages/syllable-detail.js';
import { renderSyllableFormPage } from './pages/syllable-form.js';
import { renderLearnSyllablesPage } from './pages/learn-syllables.js';
import { renderBooksListPage } from './pages/books-list.js';
import { renderFilesPage } from './pages/files.js';
import { renderBookImportPage } from './pages/book-import.js';
import { renderBookDetailsPage } from './pages/book-details.js';
import { renderBookReaderPage } from './pages/book-reader.js';
import { renderAccountSettingsPage } from './pages/account-settings.js';
import { renderTrainingHomePage } from './pages/training-home.js';
import { renderMorphologyTrainingPage } from './pages/morphology-training.js';
import { renderTrainingAdminPage } from './pages/training-admin.js';

const requireAuth = () => (getUser() ? null : '/login');
const guestOnly = () => (getUser() ? '/' : null);

function buildNavbar() {
  const user = getUser();
  const leftLinks = user
    ? h('div', { className: 'nav-actions-left' },
        h('a', { href: '/phrases', className: 'nav-link' }, 'Phrases'),
        h('a', { href: '/syllables', className: 'nav-link' }, 'Words'),
        h('a', { href: '/books', className: 'nav-link' }, 'Books'),
        h('a', { href: '/files', className: 'nav-link' }, 'Files'),
        h('a', { href: '/training', className: 'nav-link' }, 'Тренировки'),
      )
    : null;

  const rightLinks = user
    ? h('div', { className: 'nav-links' },
        h('a', { href: '/settings', className: 'nav-link', title: 'Настройки' }, user.username),
        h('button', {
          className: 'nav-button',
          onclick: async () => {
            await logout();
            navigate('/');
          },
        }, 'Logout'),
      )
    : h('div', { className: 'nav-links' },
        h('a', { href: '/login' }, 'Login'),
        h('a', { href: '/register' }, 'Register'),
      );

  return h('nav', { className: 'navbar' },
    h('div', { className: 'nav-left' },
      h('h1', null, h('a', { href: '/', className: 'brand-button' }, 'Language Helper')),
      leftLinks,
    ),
    rightLinks,
  );
}

export async function startApp() {
  const root = document.getElementById('root');
  await checkAuth();

  const navbarSlot = h('div');
  const pageRoot = h('main');
  const appEl = h('div', { className: 'app' }, navbarSlot, pageRoot);
  mount(root, appEl);

  const refreshNavbar = () => mount(navbarSlot, buildNavbar());
  refreshNavbar();
  subscribe(() => {
    refreshNavbar();
  });

  setupRouter([
    { path: '/', render: renderHomePage },
    { path: '/login', render: renderLoginPage, guard: guestOnly },
    { path: '/register', render: renderRegisterPage, guard: guestOnly },
    { path: '/secret', render: renderSecretPage, guard: requireAuth },
    { path: '/phrases', render: renderPhrasesListPage, guard: requireAuth },
    { path: '/phrases/learn', render: renderLearnPhrasesPage, guard: requireAuth },
    { path: '/phrases/:id_phrase', render: renderPhraseDetailPage, guard: requireAuth },
    { path: '/syllables', render: renderSyllablesListPage, guard: requireAuth },
    { path: '/syllables/new', render: renderSyllableFormPage, guard: requireAuth },
    { path: '/syllables/:id/edit', render: renderSyllableFormPage, guard: requireAuth },
    { path: '/syllables/learn', render: renderLearnSyllablesPage, guard: requireAuth },
    { path: '/syllables/:id', render: renderSyllableDetailPage, guard: requireAuth },
    { path: '/books', render: renderBooksListPage, guard: requireAuth },
    { path: '/books/add', render: renderBookImportPage, guard: requireAuth },
    { path: '/books/:id_book/read', render: renderBookReaderPage, guard: requireAuth },
    { path: '/books/:id_book', render: renderBookDetailsPage, guard: requireAuth },
    { path: '/files', render: renderFilesPage, guard: requireAuth },
    { path: '/settings', render: renderAccountSettingsPage, guard: requireAuth },
    { path: '/training', render: renderTrainingHomePage, guard: requireAuth },
    { path: '/training/morphology', render: renderMorphologyTrainingPage, guard: requireAuth },
    { path: '/training/admin', render: renderTrainingAdminPage, guard: requireAuth },
  ], pageRoot);
}
