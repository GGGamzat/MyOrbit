import { DiceBlock } from './DiceBlock';
import { HoroscopeBlock } from './HoroscopeBlock';
import { TarotBlock } from './TarotBlock';
import { Tile } from './Tile';
import './entertainment.css';

interface Props {
  day: string;
  today: string;
}

/**
 * Плитка «Развлечения»: три независимых блока, у каждого свои запросы и свои состояния.
 * Ошибка одного блока не мешает остальным. Метка «Развлекательный раздел» видна всегда.
 */
export function EntertainmentTile({ day, today }: Props) {
  return (
    <Tile accent="fun" icon="🔮" title="Развлечения" label="Развлекательный раздел">
      <HoroscopeBlock day={day} today={today} />
      <TarotBlock key={day} day={day} />
      <DiceBlock />
    </Tile>
  );
}