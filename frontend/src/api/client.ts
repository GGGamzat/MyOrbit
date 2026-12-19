// Единая точка работы с сетью: любая ошибка превращается в ApiError с понятным code/message/field.

export class ApiError extends Error {
  readonly status: number; // 0 — ответа не было вообще (сеть)
  readonly code: string;
  readonly field: string | null;

  constructor(status: number, code: string, message: string, field: string | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.field = field;
  }

  /** Backend недоступен: нет сети, прокси не достучался или сервер ответил 5xx без нашего формата. */
  get isUnavailable(): boolean {
    return this.code === 'network_error' || this.code === 'backend_unavailable';
  }
}

interface ErrorEnvelope {
  error: { code: string; message: string; field?: string | null };
}

function isErrorEnvelope(data: unknown): data is ErrorEnvelope {
  if (typeof data !== 'object' || data === null || !('error' in data)) return false;
  const err = (data as { error: unknown }).error;
  return (
    typeof err === 'object' &&
    err !== null &&
    typeof (err as { code?: unknown }).code === 'string' &&
    typeof (err as { message?: unknown }).message === 'string'
  );
}

function toApiError(status: number, data: unknown): ApiError {
  if (isErrorEnvelope(data)) {
    return new ApiError(status, data.error.code, data.error.message, data.error.field ?? null);
  }
  if (status >= 500) {
    // Vite-прокси при остановленном backend отвечает 500/502 с пустым телом, БД недоступна — 503
    return new ApiError(status, 'backend_unavailable', 'Сервер временно недоступен. Попробуйте позже.');
  }
  return new ApiError(status, 'http_error', `Неожиданный ответ сервера (HTTP ${status})`);
}

export async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    // Отмена запроса — не ошибка пользователя, пробрасываем как есть
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError(0, 'network_error', 'Не удалось связаться с сервером. Проверьте, что backend запущен.');
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) throw toApiError(response.status, data);
  if (data === null) throw new ApiError(response.status, 'invalid_response', 'Сервер вернул пустой или неверный ответ');
  return data as T;
}

/** Текст для пользователя из любой ошибки. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return 'Неизвестная ошибка';
}