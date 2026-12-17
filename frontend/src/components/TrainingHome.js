import React from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../App';

function TrainingHome() {
  const { user } = useAuth();

  return (
    <div className="container training-page">
      <h2>Тренировки по русскому языку</h2>
      <div className="training-cards">
        <Link to="/training/morphology" className="training-card">
          <h3>Морфология</h3>
          <p>
            Разбор слов по морфемам: приставка, корень, суффикс, окончание.
            Слово генерирует ИИ, а проверка показывает верный разбор,
            процент правильности и оценку по 5-балльной шкале.
          </p>
        </Link>
        {user?.is_admin && (
          <Link
            to="/training/admin"
            className="training-card training-card-admin"
          >
            <h3>Администрирование</h3>
            <p>
              Статистика по пользователям и дням, список выполненных заданий,
              ответов и оценок.
            </p>
          </Link>
        )}
      </div>
    </div>
  );
}

export default TrainingHome;
