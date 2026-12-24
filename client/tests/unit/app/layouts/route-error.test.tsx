import {
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from '@tanstack/react-router';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { RouteError } from '@/app/layouts/route-error';
import { createNoopLogger, LoggerProvider } from '@/shared/lib/logger';
import type { Logger } from '@/shared/lib/logger';

describe('RouteError', () => {
  it('logs the error and offers a retry', async () => {
    const logger: Logger = { ...createNoopLogger(), error: vi.fn() };
    const error = new TypeError('broken');
    const loader = vi.fn(() => {
      throw error;
    });
    const router = createRouter({
      routeTree: createRootRoute({ loader, errorComponent: RouteError }),
      history: createMemoryHistory(),
    });
    // The router reports the loader error to the console.
    vi.mocked(console.error).mockImplementation(() => undefined);
    vi.mocked(console.warn).mockImplementation(() => undefined);
    render(
      <LoggerProvider value={logger}>
        <RouterProvider router={router} />
      </LoggerProvider>,
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong');
    expect(logger.error).toHaveBeenCalledWith('Route failed', { error });
    const callsBeforeRetry = loader.mock.calls.length;
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));

    await waitFor(() => {
      expect(loader.mock.calls.length).toBeGreaterThan(callsBeforeRetry);
    });
  });
});
