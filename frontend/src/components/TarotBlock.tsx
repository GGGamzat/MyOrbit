import { useEffect, useId, useRef, useState } from 'react';
import { describeError } from '../api/client';
import { useDrawTarot, useTarot } from '../hooks/queries';
import { useToast } from '../hooks/toast';
import { TAROT_RULES, formatMoment, tarotNotice, tarotState } from '../lib/entertainment';
import { Disclaimer, FunBlock } from './FunBlock';
import { ErrorState, TileSkeleton } from './states';

/**
 * Родитель ставит key={day}: при смене дня блок создаётся заново, а значит сообщение
 * и флаг «только что вытянута» не переезжают на другой день.
 */
export function TarotBlock({ day }: { day: string }) {
  const q = useTarot(day);
  const draw = useDrawTarot();
  const toast = useToast();
  const rulesId = useId();
  const cardRef = useRef<HTMLDivElement>(null);
  const [notice, setNotice] = useState('');
  const [fresh, setFresh] = useState(false); // true только для карты, вытянутой в этой сессии по клику: ей играем анимацию

  // Кнопка после действия становится неактивной и теряет фокус: переносим его на результат,
  // чтобы пользователь с клавиатурой не «выпал» в начало страницы
  useEffect(() => {
    if (notice) cardRef.current?.focus();
  }, [notice]);

  const onDraw = () =>
    draw.mutate(day, {
      onSuccess: (result) => {
        setNotice(tarotNotice(result));
        setFresh(!result.already_drawn);
      },
      onError: (error) => toast.error(`Не удалось вытянуть карту: ${describeError(error)}`),
    });

  let content;
  if (q.isPending) {
    content = <TileSkeleton rows={3} />;
  } else if (q.isError) {
    content = <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  } else {
    const state = tarotState(q.data);
    const card = q.data.card;
    const buttonLabel = draw.isPending ? 'Тянем карту…' : state === 'drawn' ? 'Карта уже вытянута' : 'Вытянуть карту';
    content = (
      <>
        {card ? (
          <div ref={cardRef} tabIndex={-1} role="group" aria-label={`Карта Таро: ${card.name}`} className="tarot-card" data-fresh={fresh}>
            <p className="tarot-card__name">{card.name}</p>
            <p className="tarot-card__meaning">{card.meaning}</p>
            {q.data.drawn_at && <p className="muted">Вытянута: {formatMoment(q.data.drawn_at)}</p>}
          </div>
        ) : (
          <div className="tarot-back">
            <span aria-hidden="true" className="tarot-back__mark">
              ✦
            </span>
            <p>Карта ещё не вытянута</p>
          </div>
        )}
        <div>
          <button type="button" className="btn btn--primary" aria-describedby={rulesId} disabled={state !== 'ready' || draw.isPending} onClick={onDraw}>
            {buttonLabel}
          </button>
        </div>
        <p id={rulesId} className="fun-rules">
          {TAROT_RULES[state]}
        </p>
        <p role="status" aria-live="polite" className="fun-notice">
          {notice}
        </p>
        <Disclaimer text={q.data.disclaimer} />
      </>
    );
  }

  return <FunBlock title="Карта Таро">{content}</FunBlock>;
}