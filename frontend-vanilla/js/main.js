import { startApp } from './app.js';

startApp().catch((err) => {
  console.error('Failed to start app:', err);
  const root = document.getElementById('root');
  if (root) root.textContent = 'Ошибка запуска приложения';
});
