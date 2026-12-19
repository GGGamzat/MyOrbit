import { Tile, type Accent } from './Tile';

interface Props {
  accent: Accent;
  icon: string;
  title: string;
  label?: string;
  text: string;
}

export function PlaceholderTile({ accent, icon, title, label, text }: Props) {
  return (
    <Tile accent={accent} icon={icon} title={title} label={label}>
      <div className="placeholder">
        <p className="placeholder__title">Появится на следующем этапе</p>
        <p className="placeholder__text">{text}</p>
      </div>
    </Tile>
  );
}