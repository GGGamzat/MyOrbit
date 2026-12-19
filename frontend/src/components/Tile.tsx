import { useId, type ReactNode } from 'react';

export type Accent = 'profile' | 'calendar' | 'habits' | 'news' | 'fun';

interface TileProps {
  accent: Accent;
  icon: string;
  title: string;
  label?: string; // подпись-метка типа плитки: «Развлечение», «Скоро»
  actions?: ReactNode;
  children: ReactNode;
}

/** Общая оболочка плитки: цветной акцент, иконка, заголовок, область действий. */
export function Tile({ accent, icon, title, label, actions, children }: TileProps) {
  const headingId = useId();
  return (
    <section className={`tile tile--${accent}`} aria-labelledby={headingId}>
      <header className="tile__header">
        <span className="tile__icon" aria-hidden="true">
          {icon}
        </span>
        <h2 id={headingId} className="tile__title">
          {title}
        </h2>
        {label && <span className="tile__label">{label}</span>}
        {actions && <div className="tile__actions">{actions}</div>}
      </header>
      <div className="tile__body">{children}</div>
    </section>
  );
}