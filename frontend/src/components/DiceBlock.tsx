import { useId, useState } from 'react';
import { describeError } from '../api/client';
import type { DiceRollOut } from '../api/entertainmentTypes';
import { useDice, useRollDice } from '../hooks/queries';
import { useToast } from '../hooks/toast';
import { defaultSides, diceName, diceNotice, diceRules, formatMoment } from '../lib/entertainment';
import { Disclaimer, FunBlock } from './FunBlock';
import { EmptyState, ErrorState, TileSkeleton } from './states';

export function DiceBlock() {
  const q = useDice();
  const roll = useRollDice();
  const toast = useToast();
  const selectId = useId();
  const [chosen, setChosen] = useState<number | null>(null); // null: пользователь ещё не выбирал, берём кубик по умолчанию
  const [last, setLast] = useState<DiceRollOut | null>(null); // результат ТОЛЬКО текущей сессии: после перезагрузки большой результат пуст

  const onRoll = (sides: number) =>
    roll.mutate(sides, {
      onSuccess: (result) => setLast(result),
      onError: (error) => toast.error(`Не удалось бросить кубик: ${describeError(error)}`),
    });

  let content;
  if (q.isPending) {
    content = <TileSkeleton rows={3} />;
  } else if (q.isError) {
    content = <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  } else {
    const { allowed_sides: allowed, rolls, limit, disclaimer } = q.data;
    const sides = chosen ?? defaultSides(allowed);
    content = (
      <>
        <div className="dice-controls">
          <div className="field">
            <label htmlFor={selectId}>Тип кубика</label>
            <select id={selectId} className="dice-select" value={sides ?? ''} onChange={(e) => setChosen(Number(e.target.value))}>
              {allowed.map((s) => (
                <option key={s} value={s}>
                  {diceName(s)}
                </option>
              ))}
            </select>
          </div>
          <button type="button" className="btn btn--primary" disabled={sides === null || roll.isPending} onClick={() => sides !== null && onRoll(sides)}>
            {roll.isPending ? 'Бросаем…' : 'Бросить кубик'}
          </button>
        </div>
        <p className="fun-rules">{diceRules(limit)}</p>

        {/* <output> — живая область: результат озвучивается скринридером после броска. Число крупно — только украшение */}
        <output className="dice-result">
          {last && (
            <span key={last.id} className="dice-result__pop">
              <span aria-hidden="true" className="dice-result__num">
                {last.result}
              </span>
              <span>{diceNotice(last)}</span>
            </span>
          )}
        </output>

        <h4 className="subheading">История бросков</h4>
        {rolls.length === 0 ? (
          <EmptyState title="Бросков пока не было">Бросьте кубик: результат появится здесь и сохранится на сервере.</EmptyState>
        ) : (
          <ol className="dice-history">
            {rolls.map((r) => (
              <li key={r.id}>
                <span className="dice-history__roll">{`${diceName(r.sides)} → ${r.result}`}</span>{' '}
                <time dateTime={r.created_at} className="muted">
                  {formatMoment(r.created_at)}
                </time>
              </li>
            ))}
          </ol>
        )}
        <Disclaimer text={disclaimer} />
      </>
    );
  }

  return <FunBlock title="Кубик">{content}</FunBlock>;
}