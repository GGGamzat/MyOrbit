import { QueryClient } from '@tanstack/react-query';
import { ApiError } from './client';

/** Повторяем запрос один раз и только если проблема может быть временной (сеть, 5xx). 4xx повторять бессмысленно. */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failureCount < 1;
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: shouldRetry, refetchOnWindowFocus: false, staleTime: 15_000 },
      mutations: { retry: false },
    },
  });
}