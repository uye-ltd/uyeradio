import { act, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it, vi } from 'vitest';

import { APP_NAME } from '@/shared/config';
import { server } from '@tests/support';
import { renderApp } from '@tests/support/app';

const click = (role: 'button' | 'link', name: string | RegExp): Promise<void> =>
  userEvent.click(screen.getByRole(role, { name }));

const api = (path: string): string => `${window.location.origin}${path}`;

describe('station', () => {
  it('lists the channels of the server and routes to the home page', async () => {
    renderApp('/');

    expect(await screen.findByRole('link', { name: 'CHANNEL 2' })).toBeVisible();
    expect(document.title).toBe(APP_NAME);
    await click('link', APP_NAME);

    expect(await screen.findByText('Beauty.')).toBeVisible();
    expect(screen.getByRole('navigation', { name: 'Channels' })).toHaveTextContent('CHANNEL 1');
  });

  it('keeps playing across pages, follows the track, and switches channels', async () => {
    const { audio, backend, events } = renderApp('/channel/1');
    expect(await screen.findByText(/Great Escape/)).toBeVisible();
    expect(audio.played).toEqual([]);

    await click('button', 'play');
    expect(screen.getByRole('button', { name: 'stop' })).toBeVisible();
    act(() => {
      audio.emit('playing');
    });
    await waitFor(() => {
      expect(events).toHaveLength(1);
    });
    act(() => {
      backend.nextTrack(1);
    });
    expect(await screen.findByText(/Gone/)).toBeVisible();

    await click('link', /CHANNEL 2/);
    expect(await screen.findByRole('heading', { name: 'Channel 2' })).toBeVisible();
    expect(audio.src).toBe('/stream/traumprinz');
    await click('button', 'play');
    expect(audio.played).toEqual(['/stream/traumprinz', '/stream/yurets']);

    await click('button', 'stop');
    expect(audio.src).toBe('');
    expect(screen.getByRole('button', { name: 'play' })).toBeVisible();
  });

  it('follows a change of the channel list', async () => {
    const { backend, events } = renderApp('/channel/2');
    expect(await screen.findByRole('heading', { name: 'Channel 2' })).toBeVisible();
    await waitFor(() => {
      expect(events).toHaveLength(1);
    });
    const [first] = backend.channels();

    act(() => {
      events[0]!.emit('channels', '[3,1]');
      events[0]!.emit('channel', JSON.stringify({ ...first, id: 3, slug: 'three' }));
    });

    const navigation = await screen.findByRole('navigation', { name: 'Channels' });
    expect(navigation).toHaveTextContent(/CHANNEL 3.*CHANNEL 1/);
    expect(navigation).not.toHaveTextContent('CHANNEL 2');
    expect(screen.queryByRole('heading', { name: 'Channel 2' })).toBeNull();
  });

  it('offers a visitor the gateway with a way back and no save', async () => {
    renderApp('/channel/2');

    expect(await screen.findByRole('link', { name: 'sign_in' })).toHaveAttribute(
      'href',
      '/auth/login?next=%2Fchannel%2F2',
    );
    expect(screen.getByRole('link', { name: 'sign_up' })).toHaveAttribute(
      'href',
      '/auth/register?next=%2Fchannel%2F2',
    );
    expect(screen.queryByRole('button', { name: 'save' })).not.toBeInTheDocument();
  });

  it.each(['/missing', '/channel/abc', '/channel/9'])('shows not found for %s', async (path) => {
    renderApp(path);

    expect(await screen.findByRole('heading', { name: '404 NOT FOUND' })).toBeVisible();
    await waitFor(() => {
      expect(screen.getByRole('link', { name: 'somewhere else' }).getAttribute('href')).toMatch(
        /^\/channel\/[12]$/,
      );
    });
  });

  it('says that the channels did not load and retries', async () => {
    renderApp('/home');
    server.use(
      http.get(api('/api/v1/public/channels'), () => new HttpResponse(null, { status: 500 }), {
        once: true,
      }),
    );

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not load the channels.');
    await click('button', 'retry');

    expect(await screen.findByRole('link', { name: /CHANNEL 1/ })).toBeVisible();
  });
});

describe('listener', () => {
  it('saves the track on air once, until it changes', async () => {
    const { backend } = renderApp('/channel/1', { signedIn: true });
    await screen.findByText(/Great Escape/);

    await userEvent.click(await screen.findByRole('button', { name: 'save' }));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'save' })).toHaveAttribute('data-disabled');
    });
    await waitFor(() => {
      expect(backend.profile('listener')?.tracks).toHaveLength(1);
    });
    act(() => {
      backend.nextTrack(1);
    });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'save' })).not.toHaveAttribute('data-disabled');
    });
  });

  it('goes on playing a channel that falls silent, with nothing to save', async () => {
    const { audio, backend } = renderApp('/channel/1', { signedIn: true });
    await screen.findByText(/Great Escape/);
    await click('button', 'play');

    act(() => {
      backend.silence(1, true);
    });

    await waitFor(() => {
      expect(screen.queryByText(/Great Escape/)).not.toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: 'save' })).toHaveAttribute('data-disabled');
    expect(screen.getByRole('img', { name: 'Cover of the track on air' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'stop' })).toBeVisible();
    expect(audio.played).toEqual(['/stream/traumprinz']);

    act(() => {
      backend.silence(1, false);
    });
    expect(await screen.findByText(/Great Escape/)).toBeVisible();
    expect(screen.getByRole('button', { name: 'save' })).not.toHaveAttribute('data-disabled');
    expect(audio.played).toEqual(['/stream/traumprinz']);
  });

  it.each([
    [404, 'This track can no longer be saved.'],
    [500, 'Request failed with status 500'],
  ])('explains a save that answers %i', async (status, message) => {
    renderApp('/channel/1', { signedIn: true });
    await screen.findByText(/Great Escape/);
    server.use(http.post(api('/api/v1/me/tracks'), () => new HttpResponse(null, { status })));

    await userEvent.click(await screen.findByRole('button', { name: 'save' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.getByRole('button', { name: 'save' })).not.toHaveAttribute('data-disabled');
  });

  it('turns into a visitor when a save finds the session gone', async () => {
    const { backend } = renderApp('/channel/1', { signedIn: true });
    await screen.findByText(/Great Escape/);
    const save = await screen.findByRole('button', { name: 'save' });
    backend.signIn(false);

    await userEvent.click(save);

    expect(await screen.findByRole('link', { name: 'sign_in' })).toBeVisible();
  });

  it('edits the profile and shows it', async () => {
    const { backend } = renderApp('/profile_edit', { signedIn: true });
    backend.save('00000000-0000-4000-8000-000000001000');
    const bio = await screen.findByRole('textbox', { name: '@listener bio:' });

    await userEvent.clear(bio);
    await userEvent.type(bio, 'after midnight');
    await userEvent.type(screen.getByRole('spinbutton'), '7');
    await click('button', 'apply');

    await waitFor(() => {
      expect(backend.profile('listener')?.bio).toBe('after midnight');
    });
    await waitFor(() => {
      expect(screen.getByRole('spinbutton')).toHaveValue(0);
    });
    await click('link', 'cancel');
    expect(await screen.findByText('after midnight')).toBeVisible();
    expect(screen.getByRole('link', { name: '__edit' })).toBeVisible();
  });

  it('shows why the form was refused', async () => {
    renderApp('/profile_edit', { signedIn: true });
    await userEvent.type(await screen.findByRole('spinbutton'), '999');
    server.use(http.patch(api('/api/v1/me'), () => new HttpResponse(null, { status: 413 })));

    await click('button', 'apply');

    expect(await screen.findByRole('alert')).toHaveTextContent('larger than 4 MiB');
    await click('button', 'ok');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('shows another listener, and not found for a missing one', async () => {
    const { history } = renderApp('/user/other', { signedIn: true });
    expect(await screen.findByRole('heading', { name: '@other' })).toBeVisible();
    expect(await screen.findByRole('link', { name: 'profile' })).toBeVisible();

    act(() => {
      history.push('/user/nobody');
    });

    expect(await screen.findByRole('heading', { name: '404 NOT FOUND' })).toBeVisible();
  });

  it.each(['/user/listener', '/profile_edit'])('asks a visitor to sign in at %s', async (path) => {
    renderApp(path);

    expect(await screen.findByRole('heading', { name: 'Listeners only' })).toBeVisible();
    expect(screen.getByRole('link', { name: 'sign_in' })).toHaveAttribute(
      'href',
      `/auth/login?next=${encodeURIComponent(path)}`,
    );
  });

  it('logs out and reloads', async () => {
    const reload = vi.spyOn(window.location, 'reload').mockImplementation(() => undefined);
    const { backend } = renderApp('/home', { signedIn: true });

    await userEvent.click(await screen.findByRole('button', { name: 'log_out' }));

    await waitFor(() => {
      expect(reload).toHaveBeenCalledOnce();
    });
    expect(backend.signedIn).toBe(false);
  });

  it.each([
    ['username_required', 'no listener name'],
    ['username_taken', 'already has your name'],
  ] as const)('offers a way out of %s', async (refusal, message) => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined);
    const { backend } = renderApp('/channel/1', { signedIn: true });
    backend.refuse(refusal);

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(screen.queryByRole('button', { name: 'save' })).not.toBeInTheDocument();
    await click('button', 'log_in again');

    await waitFor(() => {
      expect(assign).toHaveBeenCalledWith('/auth/login?next=%2Fchannel%2F1');
    });
  });
});

describe('login_error', () => {
  it.each([
    ['denied', 'cancelled'],
    ['expired', 'took too long'],
    ['failed', 'did not succeed'],
    ['unavailable', 'unavailable right now'],
    ['other', 'did not succeed'],
  ])('explains %s once and takes it out of the address', async (reason, message) => {
    const { history } = renderApp(`/home?a=1&login_error=${reason}`);

    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    await waitFor(() => {
      expect(history.location.href).toBe('/home?a=1');
    });
    await click('button', 'ok');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});
