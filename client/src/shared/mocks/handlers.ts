import { http, HttpResponse } from 'msw';

import type { ChannelOut, Problem } from '@/shared/api';

import { silentWav } from './audio';
import { createMockBackend, MOCK_USERNAME } from './backend';
import type { MockBackend } from './backend';

const PICTURE =
  '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600"><rect width="600" height="600" fill="#764"/></svg>';

const LIBRARY_SIZE = 999;

function problem(status: number, title: string, code?: string) {
  const body: Problem = { status, title, detail: title, ...(code === undefined ? {} : { code }) };
  return HttpResponse.json(body, {
    status,
    headers: { 'Content-Type': 'application/problem+json' },
  });
}

/** The failure every private request can answer with, or null. */
function refused(backend: MockBackend) {
  if (!backend.signedIn) {
    return problem(401, 'Login required');
  }
  if (backend.refusal === 'username_required') {
    return problem(403, 'A username is required', backend.refusal);
  }
  if (backend.refusal === 'username_taken') {
    return problem(409, 'The username is taken', backend.refusal);
  }
  return null;
}

const picture = () => new HttpResponse(PICTURE, { headers: { 'Content-Type': 'image/svg+xml' } });

function eventStream(backend: MockBackend) {
  const encoder = new TextEncoder();
  let unsubscribe: (() => void) | undefined;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      const send = (channel: ChannelOut): void => {
        controller.enqueue(encoder.encode(`event: channel\ndata: ${JSON.stringify(channel)}\n\n`));
      };
      const channels = backend.channels();
      const ids = JSON.stringify(channels.map((channel) => channel.id));
      controller.enqueue(encoder.encode(`event: channels\ndata: ${ids}\n\n`));
      channels.forEach(send);
      unsubscribe = backend.listen(send);
    },
    cancel() {
      unsubscribe?.();
    },
  });
  return new HttpResponse(stream, {
    headers: { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' },
  });
}

/** Handlers implementing `openapi/openapi.json`, the gateway's `/auth/logout`, and the stream. */
export function createHandlers(baseUrl = '', backend: MockBackend = createMockBackend()) {
  const url = (path: string): string => `${baseUrl}${path}`;
  return [
    http.get(url('/live'), () => HttpResponse.json({ status: 'ok' })),
    http.get(url('/ready'), () =>
      HttpResponse.json({ status: 'ok', dependencies: { database: 'ok' } }),
    ),
    http.get(url('/api/v1/public/channels'), () =>
      HttpResponse.json({ channels: backend.channels() }),
    ),
    http.get(url('/api/v1/public/events'), () => eventStream(backend)),
    http.get(url('/api/v1/public/covers/:file'), picture),
    http.get(url('/api/v1/me'), () => {
      return refused(backend) ?? HttpResponse.json(backend.profile(MOCK_USERNAME));
    }),
    http.patch(url('/api/v1/me'), async ({ request }) => {
      const failure = refused(backend);
      if (failure) {
        return failure;
      }
      const form = await request.formData();
      const bio = form.get('bio');
      const number = form.get('avatar_number');
      if (number !== null && Number(number) > LIBRARY_SIZE) {
        return problem(422, 'The library has no avatar with this number', 'invalid_field');
      }
      backend.change({
        bio: typeof bio === 'string' ? bio.replaceAll('\r\n', '\n') : null,
        newAvatar: number !== null || form.has('avatar_file'),
        deleteIds: form.getAll('delete_track_ids').map(String),
      });
      return HttpResponse.json(backend.profile(MOCK_USERNAME));
    }),
    http.post(url('/api/v1/me/tracks'), async ({ request }) => {
      const failure = refused(backend);
      if (failure) {
        return failure;
      }
      const { play_id: playId } = (await request.json()) as { play_id: string };
      const status = backend.save(playId);
      return status === 404
        ? problem(status, 'No such play')
        : HttpResponse.json({ status: status === 201 ? 'saved' : 'already_saved' }, { status });
    }),
    http.get(url('/api/v1/users/:username'), ({ params }) => {
      if (!backend.signedIn) {
        return problem(401, 'Login required');
      }
      const profile = backend.profile(String(params['username']));
      return profile ? HttpResponse.json(profile) : problem(404, 'No such user');
    }),
    http.get(url('/api/v1/users/:username/avatars/:position'), picture),
    http.post(url('/auth/logout'), () => {
      backend.signIn(false);
      return new HttpResponse(null, { status: 204 });
    }),
    http.get(
      url('/stream/:slug'),
      () => new HttpResponse(silentWav(), { headers: { 'Content-Type': 'audio/wav' } }),
    ),
    // Not part of the server: lets a browser test change the track on air.
    http.post(url('/__mock__/tracks/:channel'), ({ params }) => {
      backend.nextTrack(Number(params['channel']));
      return new HttpResponse(null, { status: 204 });
    }),
  ];
}
