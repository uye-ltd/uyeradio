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
  it('renders the title screen and routes to the home page', async () => {
    renderApp('/');

    expect(await screen.findByRole('heading', { name: APP_NAME })).toBeVisible();
    expect(document.title).toBe(APP_NAME);
    await userEvent.click(screen.getByRole('link', { name: APP_NAME }));

    expect(await screen.findByText('Beauty.')).toBeVisible();
    expect(screen.getByRole('navigation', { name: 'Channels' })).toBeInTheDocument();
  });

  it.each([
    ['/channel/1', 'Channel 1', `CHANNEL 1 · ${APP_NAME}`],
    ['/user/listener', '@listener', `@listener · ${APP_NAME}`],
  ])('renders the shell of %s', async (path, heading, title) => {
    renderApp(path);

    expect(await screen.findByRole('heading', { name: heading })).toBeVisible();
    await waitFor(() => {
      expect(document.title).toBe(title);
    });
  });

  it('renders the shell of the profile form', async () => {
    renderApp('/profile_edit');

    expect(await screen.findByRole('contentinfo')).toBeVisible();
    await waitFor(() => {
      expect(document.title).toBe(`Edit profile · ${APP_NAME}`);
    });
  });

  it.each(['/missing', '/channel/abc'])('renders not found for %s', async (path) => {
    renderApp(path);

    expect(await screen.findByRole('heading', { name: '404 NOT FOUND' })).toBeVisible();
    expect(screen.getByRole('link', { name: 'somewhere else' })).toHaveAttribute('href', '/home');
  });
});
