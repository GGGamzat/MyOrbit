import { useId, type ReactNode } from 'react';

/** Оболочка блока внутри плитки «Развлечения»: свой заголовок и свой регион для скринридера. */
export function FunBlock({ title, children }: { title: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <section className="fun-block" aria-labelledby={headingId}>
      <h3 id={headingId} className="fun-block__title">
        {title}
      </h3>
      {children}
    </section>
  );
}

/** Текст предупреждения берём из ответа API как есть: своего текста вместо него не подставляем. */
export function Disclaimer({ text }: { text: string }) {
  return <p className="disclaimer">{text}</p>;
}