import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';

import {
  createHttpUserRepository,
  NameRefusedError,
  PlayGoneError,
  ProfileRejectedError,
  SignedOutError,
  UserNotFoundError,
} from '@/entities/user';
import { createApiClient } from '@/shared/api';
import { createHandlers, createMockBackend } from '@/shared/mocks';
import { server } from '@tests/support';

const ORIGIN = window.location.origin;
const PLAY = '00000000-0000-4000-8000-000000001000';

function setup({ signedIn = true } = {}) {
  const backend = createMockBackend({ signedIn });
  server.use(...createHandlers(ORIGIN, backend));
  return { backend, repository: createHttpUserRepository(createApiClient({ baseUrl: ORIGIN })) };
}

describe('HTTP user repository', () => {
  it('tells a visitor, a refused name, and a listener apart', async () => {
    const { backend, repository } = setup({ signedIn: false });
    await expect(repository.me()).resolves.toEqual({ status: 'anonymous' });

    backend.signIn(true);
    await expect(repository.me()).resolves.toMatchObject({
      status: 'listener',
      profile: { username: 'listener' },
    });

    for (const reason of ['username_required', 'username_taken'] as const) {
      backend.refuse(reason);
      await expect(repository.me()).resolves.toEqual({ status: 'refused', reason });
    }
  });

  it('does not take another failure for a visitor', async () => {
    const { repository } = setup();
    server.use(http.get(`${ORIGIN}/api/v1/me`, () => new HttpResponse(null, { status: 403 })));

    await expect(repository.me()).rejects.toMatchObject({ status: 403 });
  });

  it('saves a track, repeats harmlessly, and reads it back', async () => {
    const { repository } = setup();

    await repository.saveTrack(PLAY);
    await repository.saveTrack(PLAY);

    const profile = await repository.profile('listener');
    expect(profile.tracks).toMatchObject([{ id: PLAY, channelId: 1, title: 'Great Escape' }]);
  });

  it('raises domain errors', async () => {
    const { backend, repository } = setup();

    await expect(repository.saveTrack(crypto.randomUUID())).rejects.toBeInstanceOf(PlayGoneError);
    await expect(repository.profile('nobody')).rejects.toBeInstanceOf(UserNotFoundError);
    await expect(repository.change({ avatarNumber: 1000 })).rejects.toThrow(
      new ProfileRejectedError('The library has no avatar with this number'),
    );
    backend.refuse('username_taken');
    await expect(repository.saveTrack(PLAY)).rejects.toBeInstanceOf(NameRefusedError);
    backend.signIn(false);
    await expect(repository.change({ bio: 'x' })).rejects.toBeInstanceOf(SignedOutError);
    await expect(repository.profile('listener')).rejects.toBeInstanceOf(SignedOutError);
  });

  it('sends only the changed fields, a file included', async () => {
    const { repository } = setup();
    const sent: string[] = [];
    server.events.on('request:start', ({ request }) => {
      if (request.method === 'PATCH') {
        void request
          .clone()
          .formData()
          .then((form) => sent.push(...form.keys()));
      }
    });

    await repository.change({
      avatarFile: new File(['x'], 'a.png', { type: 'image/png' }),
      deleteTrackIds: [PLAY],
    });

    expect(sent).toEqual(['avatar_file', 'delete_track_ids']);
    server.events.removeAllListeners();
  });

  it('logs out at the gateway', async () => {
    const { backend, repository } = setup();

    await repository.logOut();

    expect(backend.signedIn).toBe(false);
  });
});
