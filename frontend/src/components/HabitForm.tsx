import { useId, useState, type FormEvent } from 'react';
import { ApiError } from '../api/client';

export const HABIT_COLORS: { value: string; name: string }[] = [
  { value: '#e5484d', name: 'Красный' },
  { value: '#f76b15', name: 'Оранжевый' },
  { value: '#d6a100', name: 'Жёлтый' },
  { value: '#30a46c', name: 'Зелёный' },
  { value: '#0091ff', name: 'Синий' },
  { value: '#6e56cf', name: 'Фиолетовый' },
  { value: '#d6409f', name: 'Розовый' },
  { value: '#6b7280', name: 'Серый' },
];
const EMOJI_SUGGESTIONS = ['💧', '🏃', '📚', '🧘', '🥗', '😴', '✍️', '🎸'];
const TITLE_MAX = 60;
const EMOJI_MAX = 16;

export interface HabitFormValues {
  title: string;
  emoji: string;
  color: string; // '' — без цвета
}

interface Props {
  initial?: HabitFormValues;
  submitLabel: string;
  pending: boolean;
  serverError: unknown;
  onSubmit: (values: HabitFormValues) => void;
  onCancel: () => void;
}

type Field = 'title' | 'emoji' | 'color';

export function HabitForm({ initial, submitLabel, pending, serverError, onSubmit, onCancel }: Props) {
  const uid = useId();
  const [title, setTitle] = useState(initial?.title ?? '');
  const [emoji, setEmoji] = useState(initial?.emoji ?? '');
  const [color, setColor] = useState(initial?.color ?? '');
  const [clientErrors, setClientErrors] = useState<Partial<Record<Field, string>>>({});
  const [dismissedServerError, setDismissedServerError] = useState<unknown>(null);

  // Серверная ошибка показывается, пока пользователь не начнёт править форму
  const activeServerError = serverError && serverError !== dismissedServerError ? serverError : null;
  const serverField = activeServerError instanceof ApiError ? activeServerError.field : null;
  const serverMessage = activeServerError instanceof Error ? activeServerError.message : null;
  const fieldError = (f: Field) => clientErrors[f] ?? (serverField === f ? serverMessage : null);
  const formError = serverMessage && serverField !== 'title' && serverField !== 'emoji' && serverField !== 'color' ? serverMessage : null;

  const touch = () => {
    setClientErrors({});
    setDismissedServerError(serverError);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const normalized = title.split(/\s+/).filter(Boolean).join(' ');
    const errors: Partial<Record<Field, string>> = {};
    if (normalized.length < 1 || normalized.length > TITLE_MAX) errors.title = `Название привычки: от 1 до ${TITLE_MAX} символов`;
    if ([...emoji.trim()].length > EMOJI_MAX) errors.emoji = `Эмодзи: не больше ${EMOJI_MAX} символов`;
    if (Object.keys(errors).length > 0) {
      setClientErrors(errors);
      return;
    }
    onSubmit({ title: normalized, emoji: emoji.trim(), color });
  };

  const titleErr = fieldError('title');
  const emojiErr = fieldError('emoji');

  return (
    <form className="form form--inline" onSubmit={submit} noValidate>
      <div className="field">
        <label htmlFor={`${uid}-title`}>Название</label>
        <input
          id={`${uid}-title`}
          value={title}
          maxLength={TITLE_MAX + 20}
          placeholder="Например, Пить воду"
          aria-invalid={titleErr ? true : undefined}
          aria-describedby={titleErr ? `${uid}-title-err` : undefined}
          onChange={(e) => {
            setTitle(e.target.value);
            touch();
          }}
        />
        {titleErr && (
          <p id={`${uid}-title-err`} className="field__error" role="alert">
            {titleErr}
          </p>
        )}
      </div>

      <div className="field">
        <label htmlFor={`${uid}-emoji`}>Эмодзи (необязательно)</label>
        <input
          id={`${uid}-emoji`}
          value={emoji}
          className="input--short"
          aria-invalid={emojiErr ? true : undefined}
          aria-describedby={emojiErr ? `${uid}-emoji-err` : undefined}
          onChange={(e) => {
            setEmoji(e.target.value);
            touch();
          }}
        />
        <div className="emoji-picks">
          {EMOJI_SUGGESTIONS.map((e) => (
            <button
              key={e}
              type="button"
              className="emoji-pick"
              aria-label={`Выбрать эмодзи ${e}`}
              onClick={() => {
                setEmoji(e);
                touch();
              }}
            >
              {e}
            </button>
          ))}
        </div>
        {emojiErr && (
          <p id={`${uid}-emoji-err`} className="field__error" role="alert">
            {emojiErr}
          </p>
        )}
      </div>

      <fieldset className="field">
        <legend>Цвет</legend>
        <div className="swatches">
          <label className="swatch swatch--none">
            <input type="radio" name={`${uid}-color`} checked={color === ''} onChange={() => { setColor(''); touch(); }} />
            <span>Без цвета</span>
          </label>
          {HABIT_COLORS.map((c) => (
            <label key={c.value} className="swatch" title={c.name}>
              <input type="radio" name={`${uid}-color`} aria-label={c.name} checked={color === c.value} onChange={() => { setColor(c.value); touch(); }} />
              <span className="swatch__dot" style={{ background: c.value }} aria-hidden="true" />
            </label>
          ))}
        </div>
        {fieldError('color') && (
          <p className="field__error" role="alert">
            {fieldError('color')}
          </p>
        )}
      </fieldset>

      {formError && (
        <p className="field__error" role="alert">
          {formError}
        </p>
      )}

      <div className="form__actions">
        <button type="submit" className="btn btn--primary" disabled={pending}>
          {pending ? 'Сохраняем…' : submitLabel}
        </button>
        <button type="button" className="btn" onClick={onCancel} disabled={pending}>
          Отмена
        </button>
      </div>
    </form>
  );
}