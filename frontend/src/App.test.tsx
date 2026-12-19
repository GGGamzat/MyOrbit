import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import App from './App';
import { makeCard, makeDice, makeHoroscope, makeTarotDay } from './test/entertainmentFixtures';
import { interests, json, jsonResponse, makeCalendar, makeDay, makeHabit, makeProfile, mockApi, errorResponse, TODAY } from './test/mockApi';
import { makeAdaptation, makeNews, makeNewsItem } from './test/newsFixtures';
import { renderWithProviders } from './test/render';

const baseRoutes = {
  'GET /api/today': json({ today: TODAY, timezone: 'UTC' }),
  'GET /api/interests': json(interests),
  'GET /api/profile': json(makeProfile()),
  'GET /api/habits': json([makeHabit(1, 'Пить воду')]),
  'GET /api/calendar/2026/12': json(makeCalendar(2026, 12)),
  // Развлечения: сегодня и вчера (в тестах выбирается 11 декабря)
  'GET /api/horoscope/2026-12-12': json(makeHoroscope(TODAY)),
  'GET /api/horoscope/2026-12-11': json(makeHoroscope('2026-12-11')),
  'GET /api/tarot/2026-12-12': json(makeTarotDay(TODAY)),
  'GET /api/tarot/2026-12-11': json(makeTarotDay('2026-12-11')),
  'GET /api/dice': json(makeDice()),
  // Новости (от выбранного дня не зависят)
  'GET /api/news': json(makeNews([makeNewsItem(1), makeNewsItem(2)])),
  'GET /api/news/adaptation': json(makeAdaptation()),
};

const titlesOf = (list: HTMLElement) => within(list).getAllByRole('heading', { level: 3 }).map((h) => h.textContent);

describe('Страница целиком', () => {
  it('без профиля показывает онбординг, а не плитки', async () => {
    mockApi({ ...baseRoutes, 'GET /api/profile': () => errorResponse(404, 'profile_not_found', 'Профиль ещё не создан') });
    renderWithProviders(<App />);
    expect(await screen.findByRole('heading', { name: 'Добро пожаловать в MyOrbit' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Календарь' })).not.toBeInTheDocument();
  });

  it('выбор дня в календаре меняет отметки привычек и пишет день в URL', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/habits/day/2026-12-12': json(makeDay(TODAY, [{ id: 1, title: 'Пить воду', done: false }])),
      'GET /api/habits/day/2026-12-11': json(makeDay('2026-12-11', [{ id: 1, title: 'Пить воду', done: true }])),
    });
    renderWithProviders(<App />);

    const habit = await screen.findByRole('checkbox', { name: 'Пить воду' });
    expect(habit).not.toBeChecked();
    expect(screen.getByText('Выполнено 0 из 1')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /^11 декабря 2026/ }));

    await screen.findByText('Выполнено 1 из 1');
    expect(screen.getByRole('checkbox', { name: 'Пить воду' })).toBeChecked();
    expect(window.location.search).toBe('?day=2026-12-11');
    expect(screen.getByText('Прошедший день')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'К сегодняшнему дню' }));
    await screen.findByText('Выполнено 0 из 1');
    expect(window.location.search).toBe('');
  });

  it('смена дня в календаре перестраивает гороскоп и Таро', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/habits/day/2026-12-12': json(makeDay(TODAY, [])),
      'GET /api/habits/day/2026-12-11': json(makeDay('2026-12-11', [])),
      'GET /api/tarot/2026-12-11': json(makeTarotDay('2026-12-11', { card: makeCard(), drawn_at: '2026-12-11T09:00:00Z', can_draw: false })),
    });
    renderWithProviders(<App />);

    expect(await screen.findByText('Телец: общий текст на 2026-12-12')).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: /Карта Таро:/ })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /^11 декабря 2026/ }));

    expect(await screen.findByText('Телец: общий текст на 2026-12-11')).toBeInTheDocument();
    expect(screen.queryByText('Телец: общий текст на 2026-12-12')).not.toBeInTheDocument();
    expect(await screen.findByRole('group', { name: 'Карта Таро: Шут' })).toBeInTheDocument();
  });

  it('открывает страницу на дне из URL', async () => {
    window.history.replaceState(null, '', '/?day=2026-12-11');
    mockApi({
      ...baseRoutes,
      'GET /api/habits/day/2026-12-11': json(makeDay('2026-12-11', [{ id: 1, title: 'Пить воду', done: true }])),
    });
    renderWithProviders(<App />);
    expect(await screen.findByRole('checkbox', { name: 'Пить воду' })).toBeChecked();
    expect(screen.getByRole('button', { name: /^11 декабря 2026/ })).toHaveAttribute('aria-pressed', 'true');
  });

  it('сегодня и будущие дни обозначены в календаре и доступны для выбора', async () => {
    mockApi({ ...baseRoutes, 'GET /api/habits/day/2026-12-12': json(makeDay(TODAY, [])) });
    renderWithProviders(<App />);
    const today = await screen.findByRole('button', { name: /^12 декабря 2026, сегодня/ });
    expect(today).toHaveAttribute('aria-current', 'date');
    expect(screen.getByRole('button', { name: /^13 декабря 2026, будущий день/ })).toBeEnabled();
  });

  it('недоступный backend: одна понятная ошибка с повтором, без белого экрана', async () => {
    mockApi({});
    renderWithProviders(<App />);
    expect(await screen.findByText('Сервер недоступен')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Повторить' })).toBeInTheDocument();
  });

  it('ошибка одной плитки не блокирует остальные', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/habits/day/2026-12-12': () => jsonResponse(makeDay(TODAY, [{ id: 1, title: 'Пить воду', done: false }])),
      'GET /api/calendar/2026/12': () => errorResponse(500, 'internal', 'Календарь сломался'),
    });
    renderWithProviders(<App />);
    expect(await screen.findByText('Календарь сломался')).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'Пить воду' })).toBeInTheDocument();
    const profile = screen.getByRole('region', { name: 'Профиль' });
    expect(await within(profile).findByText('26 лет')).toBeInTheDocument();
  });

  it('плитка новостей показывает подборку, а смена дня её не перезагружает', async () => {
    const { calls } = mockApi({
      ...baseRoutes,
      'GET /api/habits/day/2026-12-12': json(makeDay(TODAY, [])),
      'GET /api/habits/day/2026-12-11': json(makeDay('2026-12-11', [])),
    });
    renderWithProviders(<App />);
    const list = await screen.findByRole('list', { name: 'Список новостей' });
    expect(titlesOf(list)).toEqual(['Новость 1', 'Новость 2']);

    await userEvent.click(screen.getByRole('button', { name: /^11 декабря 2026/ }));
    await screen.findByText('Телец: общий текст на 2026-12-11');

    expect(calls.filter((c) => c.path.startsWith('/api/news?'))).toHaveLength(1);
  });

  it('смена интересов в профиле пересчитывает подборку новостей и объясняет, что изменилось', async () => {
    let current = ['technology'];
    const newsFor = () => {
      const science = current.includes('science');
      return makeNews(
        (science ? [2, 1] : [1, 2]).map((n, i) => makeNewsItem(n, { rank: i + 1, position_without_adaptation: i + 1 })),
        { profile_snapshot: { interests: current, mode: 'personalized', profile_updated_at: '2026-12-12T10:00:00Z' } },
      );
    };
    const { calls } = mockApi({
      ...baseRoutes,
      'GET /api/profile': () => jsonResponse(makeProfile({ interests: current })),
      'PUT /api/profile': ({ body }) => {
        current = (body as { interests: string[] }).interests;
        return jsonResponse(makeProfile({ interests: current }));
      },
      'GET /api/news': () => jsonResponse(newsFor()),
      'GET /api/habits/day/2026-12-12': json(makeDay(TODAY, [])),
    });
    renderWithProviders(<App />);
    expect(titlesOf(await screen.findByRole('list', { name: 'Список новостей' }))).toEqual(['Новость 1', 'Новость 2']);

    const profile = screen.getByRole('region', { name: 'Профиль' });
    await userEvent.click(within(profile).getByRole('button', { name: 'Изменить' }));
    await userEvent.click(await within(profile).findByRole('checkbox', { name: 'Наука' }));
    await userEvent.click(within(profile).getByRole('checkbox', { name: 'Технологии' }));
    await userEvent.click(within(profile).getByRole('button', { name: 'Сохранить' }));

    expect(await screen.findByText(/Интересы изменены, добавлено: Наука, убрано: Технологии/)).toBeInTheDocument();
    expect(titlesOf(screen.getByRole('list', { name: 'Список новостей' }))).toEqual(['Новость 2', 'Новость 1']);
    expect(calls.filter((c) => c.method === 'GET' && c.path.startsWith('/api/news?')).length).toBeGreaterThanOrEqual(2);
  });
});