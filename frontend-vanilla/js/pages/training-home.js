import { h } from '../core/dom.js';
import { getUser } from '../core/auth.js';

export function renderTrainingHomePage(root) {
  const user = getUser();
  root.appendChild(h('div', { className: 'container training-page' },
    h('h2', null, 'Тренировки по русскому языку'),
    h('div', { className: 'training-cards' },
      h('a', { href: '/training/morphology', className: 'training-card' },
        h('h3', null, 'Морфология'),
        h('p', null, 'Разбор слов по морфемам: приставка, корень, суффикс, окончание. Слово генерирует ИИ, а проверка показывает верный разбор, процент правильности и оценку по 5-балльной шкале.'),
      ),
      user && user.is_admin ? h('a', { href: '/training/admin', className: 'training-card training-card-admin' },
        h('h3', null, 'Администрирование'),
        h('p', null, 'Статистика по пользователям и дням, список выполненных заданий, ответов и оценок.'),
      ) : null,
    ),
  ));
}
