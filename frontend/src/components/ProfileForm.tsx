import { useId, useState, type FormEvent } from 'react';
import { ApiError } from '../api/client';
import type { ProfileOut } from '../api/types';
import { useInterests, useSaveProfile } from '../hooks/queries';
import { useToast } from '../hooks/toast';
import { validateBirthDate } from '../lib/dates';
import { ErrorState, TileSkeleton } from './states';

interface Props {
  today: string;
  initial?: ProfileOut;
  submitLabel: string;
  successMessage: string;
  onSaved?: () => void;
  onCancel?: () => void;
}

interface Errors {
  birth_date?: string;
  interests?: string;
  form?: string;
}

/** Одна форма и для онбординга, и для редактирования профиля. */
export function ProfileForm({ today, initial, submitLabel, successMessage, onSaved, onCancel }: Props) {
  const uid = useId();
  const interestsQ = useInterests();
  const save = useSaveProfile();
  const toast = useToast();

  const [birth, setBirth] = useState(initial?.birth_date ?? '');
  const [selected, setSelected] = useState<string[]>(initial?.interests ?? []);
  const [errors, setErrors] = useState<Errors>({});

  const toggle = (id: string) => {
    setSelected((list) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]));
    setErrors((e) => ({ ...e, interests: undefined }));
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    const birthError = validateBirthDate(birth, today);
    if (birthError) {
      setErrors({ birth_date: birthError });
      return;
    }
    setErrors({});
    save.mutate(
      { birth_date: birth, interests: selected },
      {
        onSuccess: () => {
          toast.success(successMessage);
          onSaved?.();
        },
        onError: (error) => {
          // Ошибка сервера с field привязывается к своему полю, остальные показываем над кнопкой
          if (error instanceof ApiError && (error.field === 'birth_date' || error.field === 'interests')) {
            setErrors({ [error.field]: error.message });
          } else {
            setErrors({ form: error.message });
          }
        },
      },
    );
  };

  const birthId = `${uid}-birth`;
  const birthErrId = `${uid}-birth-err`;
  const interestsErrId = `${uid}-interests-err`;

  return (
    <form className="form" onSubmit={onSubmit} noValidate>
      <div className="field">
        <label htmlFor={birthId}>Дата рождения</label>
        <input
          id={birthId}
          type="date"
          value={birth}
          min="1900-01-01"
          max={today}
          aria-invalid={errors.birth_date ? true : undefined}
          aria-describedby={errors.birth_date ? birthErrId : undefined}
          onChange={(e) => {
            setBirth(e.target.value);
            setErrors((er) => ({ ...er, birth_date: undefined }));
          }}
        />
        {errors.birth_date && (
          <p id={birthErrId} className="field__error" role="alert">
            {errors.birth_date}
          </p>
        )}
      </div>

      <fieldset className="field" aria-describedby={errors.interests ? interestsErrId : undefined}>
        <legend>Интересы</legend>
        {interestsQ.isPending && <TileSkeleton rows={2} />}
        {interestsQ.isError && <ErrorState error={interestsQ.error} onRetry={() => void interestsQ.refetch()} title="Не удалось загрузить интересы" />}
        {interestsQ.data && (
          <div className="chips">
            {interestsQ.data.map((item) => (
              <label key={item.id} className="chip">
                <input type="checkbox" checked={selected.includes(item.id)} onChange={() => toggle(item.id)} />
                <span>{item.title}</span>
              </label>
            ))}
          </div>
        )}
        <p className="field__hint" aria-live="polite">
          Выбрано: {selected.length}. Интересы влияют на подбор новостей.
        </p>
        {errors.interests && (
          <p id={interestsErrId} className="field__error" role="alert">
            {errors.interests}
          </p>
        )}
      </fieldset>

      {errors.form && (
        <p className="field__error" role="alert">
          {errors.form}
        </p>
      )}

      <div className="form__actions">
        <button type="submit" className="btn btn--primary" disabled={save.isPending}>
          {save.isPending ? 'Сохраняем…' : submitLabel}
        </button>
        {onCancel && (
          <button type="button" className="btn" onClick={onCancel} disabled={save.isPending}>
            Отмена
          </button>
        )}
      </div>
    </form>
  );
}