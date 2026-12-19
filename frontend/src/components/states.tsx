import type { ReactNode } from 'react';
import { ApiError } from '../api/client';

export function TileSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="skeleton" role="status" aria-busy="true">
      <span className="sr-only">Загрузка…</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="skeleton__row" style={{ width: `${100 - i * 12}%` }} />
      ))}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="state state--empty">
      <p className="state__title">{title}</p>
      {children && <p className="state__text">{children}</p>}
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry, title = 'Не удалось загрузить данные' }: { error: unknown; onRetry: () => void; title?: string }) {
  const unavailable = error instanceof ApiError && error.isUnavailable;
  const message = error instanceof Error ? error.message : 'Неизвестная ошибка';
  return (
    <div className="state state--error" role="alert">
      <p className="state__title">{unavailable ? 'Сервер недоступен' : title}</p>
      <p className="state__text">{message}</p>
      <button type="button" className="btn" onClick={onRetry}>
        Повторить
      </button>
    </div>
  );
}