import { createMemoryHistory } from '@tanstack/react-router';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { App } from '@/app/app';
import type { AppDependencies } from '@/app/composition/dependencies';
import { createApiClient } from '@/shared/api';
import { APP_NAME } from '@/shared/config';
import { createNoopLogger } from '@/shared/lib/logger';
import { createTestQueryClient } from '@tests/support';

function renderApp(path: string): void {
  const dependencies: AppDependencies = {
    logger: createNoopLogger(),
    queryClient: createTestQueryClient(),
    apiClient: createApiClient({ baseUrl: '' }),
  };
  render(
    <App dependencies={dependencies} history={createMemoryHistory({ initialEntries: [path] })} />,
  );
}

describe('App', () => {
  it('renders the home page', async () => {
    renderApp('/');

    expect(await screen.findByRole('heading', { name: APP_NAME })).toBeVisible();
    expect(document.title).toBe(APP_NAME);
  });

  it('renders the not-found page for unknown URLs and links home', async () => {
    renderApp('/missing');

    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeVisible();
    await waitFor(() => {
      expect(document.title).toBe(`Page not found · ${APP_NAME}`);
    });
    await userEvent.click(screen.getByRole('link', { name: 'Go home' }));

    expect(await screen.findByRole('heading', { name: APP_NAME })).toBeVisible();
  });
});
