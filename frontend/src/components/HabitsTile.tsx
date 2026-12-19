import { useState } from 'react';
import { describeError } from '../api/client';
import type { DayHabitOut, HabitOut } from '../api/types';
import { useArchiveHabit, useCreateHabit, useDay, useHabits, useSetCheck, useUpdateHabit } from '../hooks/queries';
import { useToast } from '../hooks/toast';
import { formatLongDate } from '../lib/dates';
import { HabitForm, type HabitFormValues } from './HabitForm';
import { HabitHistory } from './HabitHistory';
import { EmptyState, ErrorState, TileSkeleton } from './states';
import { Tile } from './Tile';

interface RowProps {
  habit: DayHabitOut;
  full: HabitOut | undefined;
  day: string;
  today: string;
}

function HabitRow({ habit, full, day, today }: RowProps) {
  const toast = useToast();
  const setCheck = useSetCheck();
  const update = useUpdateHabit();
  const archive = useArchiveHabit();
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [showHistory, setShowHistory] = useState(false);

  const onCheck = (done: boolean) =>
    setCheck.mutate(
      { habitId: habit.id, day, done },
      {
        onError: (error) =>
          toast.error(`Не удалось сохранить отметку «${habit.title}» за ${formatLongDate(day)}: ${describeError(error)}`),
      },
    );

  const onEdit = (values: HabitFormValues) => {
    if (!full) return;
    const patch: { title?: string; emoji?: string | null; color?: string | null } = {};
    if (values.title !== habit.title) patch.title = values.title;
    if ((values.emoji || null) !== habit.emoji) patch.emoji = values.emoji || null;
    if ((values.color || null) !== habit.color) patch.color = values.color || null;
    if (Object.keys(patch).length === 0) {
      setEditing(false);
      return;
    }
    update.mutate(
      { id: habit.id, patch },
      {
        onSuccess: () => {
          toast.success(`Привычка «${values.title}» обновлена`);
          setEditing(false);
        },
      },
    );
  };

  const onArchive = () =>
    archive.mutate(habit.id, {
      onSuccess: () => toast.success(`Привычка «${habit.title}» в архиве. История сохранена.`),
      onError: (error) => {
        setConfirming(false);
        toast.error(`Не удалось архивировать «${habit.title}»: ${describeError(error)}`);
      },
    });

  if (editing) {
    return (
      <li className="habit habit--editing">
        <HabitForm
          initial={{ title: habit.title, emoji: habit.emoji ?? '', color: habit.color ?? '' }}
          submitLabel="Сохранить"
          pending={update.isPending}
          serverError={update.error}
          onSubmit={onEdit}
          onCancel={() => {
            update.reset();
            setEditing(false);
          }}
        />
      </li>
    );
  }

  const stats = full?.stats;
  return (
    <li className="habit" style={habit.color ? { borderLeftColor: habit.color } : undefined}>
      <div className="habit__main">
        <label className="habit__check">
          <input
            type="checkbox"
            checked={habit.done}
            disabled={!habit.can_check || setCheck.isPending}
            onChange={(e) => onCheck(e.target.checked)}
          />
          {habit.emoji && (
            <span aria-hidden="true" className="habit__emoji">
              {habit.emoji}
            </span>
          )}
          <span className="habit__title">{habit.title}</span>
        </label>
        {!habit.can_check && <span className="muted habit__note">Будущий день: отметить нельзя</span>}
      </div>

      {stats && (
        <p className="habit__stats">
          Серия: {stats.current_streak} · рекорд: {stats.best_streak} · 30 дней: {stats.completion_30d.done} из {stats.completion_30d.total} (
          {stats.completion_30d.percent}%)
        </p>
      )}

      <div className="habit__actions">
        <button type="button" className="btn btn--small" aria-expanded={showHistory} onClick={() => setShowHistory((v) => !v)}>
          {showHistory ? 'Скрыть историю' : 'История'}
        </button>
        <button type="button" className="btn btn--small" onClick={() => setEditing(true)}>
          Изменить
        </button>
        {confirming ? (
          <>
            <button type="button" className="btn btn--small btn--danger" onClick={onArchive} disabled={archive.isPending}>
              Да, в архив
            </button>
            <button type="button" className="btn btn--small" onClick={() => setConfirming(false)}>
              Отмена
            </button>
          </>
        ) : (
          <button type="button" className="btn btn--small" onClick={() => setConfirming(true)}>
            В архив
          </button>
        )}
      </div>

      {showHistory && <HabitHistory habitId={habit.id} startDate={full?.start_date ?? '0000-01-01'} today={today} />}
    </li>
  );
}

interface Props {
  day: string;
  today: string;
}

export function HabitsTile({ day, today }: Props) {
  const toast = useToast();
  const dayQ = useDay(day);
  const habitsQ = useHabits();
  const create = useCreateHabit();
  const [creating, setCreating] = useState(false);

  const onCreate = (values: HabitFormValues) =>
    create.mutate(
      { title: values.title, emoji: values.emoji || null, color: values.color || null },
      {
        onSuccess: () => {
          toast.success(`Привычка «${values.title}» создана`);
          setCreating(false);
        },
      },
    );

  const openForm = () => {
    create.reset();
    setCreating(true);
  };

  const newButton = (
    <button type="button" className="btn btn--small btn--primary" aria-expanded={creating} onClick={() => (creating ? setCreating(false) : openForm())}>
      Новая привычка
    </button>
  );

  let content;
  if (dayQ.isPending || habitsQ.isPending) {
    content = <TileSkeleton rows={4} />;
  } else if (dayQ.isError) {
    content = <ErrorState error={dayQ.error} onRetry={() => void dayQ.refetch()} />;
  } else if (habitsQ.isError) {
    content = <ErrorState error={habitsQ.error} onRetry={() => void habitsQ.refetch()} />;
  } else if (habitsQ.data.length === 0) {
    content = (
      <EmptyState title="Привычек пока нет" action={!creating ? <button type="button" className="btn btn--primary" onClick={openForm}>Создать первую привычку</button> : undefined}>
        Добавьте первую: название, эмодзи и цвет. Отметки ставятся за выбранный день.
      </EmptyState>
    );
  } else if (dayQ.data.habits.length === 0) {
    content = (
      <EmptyState title="В этот день привычек ещё не было">
        Привычка появляется в календаре со дня создания, раньше отметить её нельзя.
      </EmptyState>
    );
  } else {
    const habits = dayQ.data.habits;
    const done = habits.filter((h) => h.done).length;
    const byId = new Map(habitsQ.data.map((h) => [h.id, h]));
    content = (
      <>
        <p className="summary" aria-live="polite">
          {dayQ.data.is_future ? 'Будущий день: отмечать привычки пока нельзя' : `Выполнено ${done} из ${habits.length}`}
        </p>
        <ul className="habit-list">
          {habits.map((h) => (
            <HabitRow key={h.id} habit={h} full={byId.get(h.id)} day={day} today={today} />
          ))}
        </ul>
      </>
    );
  }

  return (
    <Tile accent="habits" icon="✅" title="Привычки" label={formatLongDate(day)} actions={newButton}>
      {creating && (
        <HabitForm submitLabel="Создать" pending={create.isPending} serverError={create.error} onSubmit={onCreate} onCancel={() => setCreating(false)} />
      )}
      {content}
    </Tile>
  );
}