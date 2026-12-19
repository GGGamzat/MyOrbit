import { useState } from 'react';
import { useInterests, useProfile } from '../hooks/queries';
import { formatLongDate, pluralize } from '../lib/dates';
import { ProfileForm } from './ProfileForm';
import { ErrorState, TileSkeleton } from './states';
import { Tile } from './Tile';

export function ProfileTile({ today }: { today: string }) {
  const profileQ = useProfile();
  const interestsQ = useInterests();
  const [editing, setEditing] = useState(false);

  const profile = profileQ.data;
  const titles = new Map((interestsQ.data ?? []).map((i) => [i.id, i.title]));

  const actions =
    profile && !editing ? (
      <button type="button" className="btn btn--small" onClick={() => setEditing(true)}>
        Изменить
      </button>
    ) : undefined;

  let body;
  if (profileQ.isPending) {
    body = <TileSkeleton rows={4} />;
  } else if (profileQ.isError) {
    body = <ErrorState error={profileQ.error} onRetry={() => void profileQ.refetch()} />;
  } else if (!profile) {
    body = null; // профиля нет: App показывает онбординг вместо плиток
  } else if (editing) {
    body = (
      <ProfileForm
        today={today}
        initial={profile}
        submitLabel="Сохранить"
        successMessage="Профиль сохранён"
        onSaved={() => setEditing(false)}
        onCancel={() => setEditing(false)}
      />
    );
  } else {
    const bd = profile.birthday;
    const birthdayText = bd.is_today
      ? 'Сегодня день рождения! 🎂'
      : bd.is_tomorrow
        ? 'Завтра день рождения'
        : `${formatLongDate(bd.next_date, { year: true })}, через ${bd.days_until} ${pluralize(bd.days_until, ['день', 'дня', 'дней'])}`;
    body = (
      <>
        <dl className="facts">
          <div>
            <dt>Возраст</dt>
            <dd>
              {profile.age} {pluralize(profile.age, ['год', 'года', 'лет'])}
            </dd>
          </div>
          <div>
            <dt>Знак зодиака</dt>
            <dd>
              <span aria-hidden="true">{profile.zodiac.symbol} </span>
              {profile.zodiac.name}
              <span className="muted"> · {profile.zodiac.date_range}</span>
            </dd>
          </div>
          <div>
            <dt>Ближайший день рождения</dt>
            <dd>{birthdayText}</dd>
          </div>
        </dl>
        <h3 className="subheading">Интересы</h3>
        {profile.interests.length === 0 ? (
          <p className="muted">Интересы не выбраны. Нажмите «Изменить», чтобы добавить.</p>
        ) : (
          <ul className="tags">
            {profile.interests.map((id) => (
              <li key={id} className="tag">
                {titles.get(id) ?? id}
              </li>
            ))}
          </ul>
        )}
      </>
    );
  }

  return (
    <Tile accent="profile" icon="👤" title="Профиль" actions={actions}>
      {body}
    </Tile>
  );
}