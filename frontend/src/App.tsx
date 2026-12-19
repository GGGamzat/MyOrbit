import type { ReactNode } from 'react';
import { CalendarTile } from './components/CalendarTile';
import { DayBar } from './components/DayBar';
import { EntertainmentTile } from './components/EntertainmentTile';
import { HabitsTile } from './components/HabitsTile';
import { NewsTile } from './components/NewsTile';
import { Onboarding } from './components/Onboarding';
import { ProfileTile } from './components/ProfileTile';
import { ErrorState, TileSkeleton } from './components/states';
import { Tile } from './components/Tile';
import { TileBoundary } from './components/TileBoundary';
import { useSelectedDay } from './hooks/useSelectedDay';
import { useProfile, useToday } from './hooks/queries';

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header__inner">
          <span className="brand">
            <span aria-hidden="true">🪐</span> MyOrbit
          </span>
          <span className="app-header__tagline">личный кабинет</span>
        </div>
      </header>
      <main className="app-main">{children}</main>
    </div>
  );
}

function PageSkeleton() {
  return (
    <Shell>
      <div className="board">
        {(['profile', 'calendar', 'habits'] as const).map((accent) => (
          <Tile key={accent} accent={accent} icon="⏳" title="Загрузка">
            <TileSkeleton rows={4} />
          </Tile>
        ))}
      </div>
    </Shell>
  );
}

function Board({ today }: { today: string }) {
  const { day, selectDay } = useSelectedDay(today);
  return (
    <Shell>
      <DayBar day={day} today={today} onSelect={selectDay} />
      <div className="board">
        <TileBoundary accent="profile" icon="👤" title="Профиль">
          <ProfileTile today={today} />
        </TileBoundary>
        <TileBoundary accent="calendar" icon="📅" title="Календарь">
          <CalendarTile selectedDay={day} onSelect={selectDay} />
        </TileBoundary>
        <TileBoundary accent="habits" icon="✅" title="Привычки">
          <HabitsTile day={day} today={today} />
        </TileBoundary>
        {/* Новости от выбранного дня не зависят (в API нет параметра даты), поэтому day плитке не передаётся */}
        <TileBoundary accent="news" icon="📰" title="Новости">
          <NewsTile />
        </TileBoundary>
        <TileBoundary accent="fun" icon="🔮" title="Развлечения">
          <EntertainmentTile day={day} today={today} />
        </TileBoundary>
      </div>
    </Shell>
  );
}

export default function App() {
  const todayQ = useToday();
  const profileQ = useProfile();

  if (todayQ.isPending || profileQ.isPending) return <PageSkeleton />;

  // Без «сегодня» нельзя построить ни одну плитку, поэтому здесь единственное место, где ошибка занимает всю страницу
  if (todayQ.isError) {
    return (
      <Shell>
        <ErrorState
          error={todayQ.error}
          title="Страница не может определить сегодняшний день"
          onRetry={() => {
            void todayQ.refetch();
            void profileQ.refetch();
          }}
        />
      </Shell>
    );
  }

  // Профиля нет: онбординг. Ошибка загрузки профиля (data === undefined) сюда не попадает, её покажет плитка
  if (profileQ.data === null) {
    return (
      <Shell>
        <Onboarding today={todayQ.data} />
      </Shell>
    );
  }

  return <Board today={todayQ.data} />;
}