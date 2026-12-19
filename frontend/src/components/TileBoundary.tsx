import { Component, type ReactNode } from 'react';
import { Tile, type Accent } from './Tile';
import { ErrorState } from './states';

interface Props {
  accent: Accent;
  icon: string;
  title: string;
  children: ReactNode;
}

/** Граница ошибок на плитку: исключение при отрисовке одной плитки не роняет остальные. */
export class TileBoundary extends Component<Props, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error) {
    console.error('Ошибка в плитке', this.props.title, error);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const { accent, icon, title } = this.props;
    return (
      <Tile accent={accent} icon={icon} title={title}>
        <ErrorState error={error} title="Плитка не отрисовалась" onRetry={() => this.setState({ error: null })} />
      </Tile>
    );
  }
}