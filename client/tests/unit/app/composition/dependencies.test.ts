import { describe, expect, it, vi } from 'vitest';

import { createDependencies, createQueryClient } from '@/app/composition/dependencies';
import { ApiError, healthLive, NetworkError } from '@/shared/api';
import { readAppConfig } from '@/shared/config';
import { createNoopLogger } from '@/shared/lib/logger';
import type { Logger } from '@/shared/lib/logger';
import { createHandlers } from '@/shared/mocks';
import { server } from '@tests/support';

describe('createDependencies', () => {
  it('wires the API client to the configured API', async () => {
    server.use(...createHandlers('https://api.example.com'));

    const dependencies = createDependencies(
      readAppConfig({ API_BASE_URL: 'https://api.example.com' }),
      createNoopLogger(),
    );

    const { data } = await healthLive({ client: dependencies.apiClient });
    expect(data).toEqual({ status: 'ok' });
  });
});

describe('createQueryClient', () => {
  it('logs failed queries and mutations', async () => {
    const logger: Logger = { ...createNoopLogger(), error: vi.fn() };
    const client = createQueryClient(logger);
    const error = new Error('boom');

    await client
      .query({ queryKey: ['x'], queryFn: () => Promise.reject(error), retry: false })
      .catch(() => undefined);
    await client
      .getMutationCache()
      .build(client, { mutationKey: ['m'], mutationFn: () => Promise.reject(error) })
      .execute(undefined)
      .catch(() => undefined);

    expect(logger.error).toHaveBeenCalledWith('Query failed', { error, queryKey: ['x'] });
    expect(logger.error).toHaveBeenCalledWith('Mutation failed', { error, mutationKey: ['m'] });
  });
});

describe('createQueryClient retries', () => {
  const retry = createQueryClient(createNoopLogger()).getDefaultOptions().queries?.retry;
  const shouldRetry = (failureCount: number, error: Error): unknown =>
    typeof retry === 'function' ? retry(failureCount, error) : retry;

  it('retries a transient failure once', () => {
    const error = new NetworkError(new TypeError('Failed to fetch'));

    expect(shouldRetry(0, error)).toBe(true);
    expect(shouldRetry(1, error)).toBe(false);
  });

  it('does not retry client errors or invalid responses', () => {
    expect(shouldRetry(0, new ApiError(404, undefined, undefined))).toBe(false);
    expect(shouldRetry(0, new Error('invalid response'))).toBe(false);
  });
});
