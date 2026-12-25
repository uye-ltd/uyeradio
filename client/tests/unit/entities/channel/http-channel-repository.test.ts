import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { createHttpChannelRepository } from '@/entities/channel';
import { createApiClient } from '@/shared/api';
import { createNoopLogger } from '@/shared/lib/logger';
import { createHandlers, createMockBackend } from '@/shared/mocks';
import { server } from '@tests/support';
import { FakeEventSource } from '@tests/support/event-source';

const ORIGIN = 'https://api.example.com';

function setup() {
  const sources: FakeEventSource[] = [];
  const logger = { ...createNoopLogger(), warn: vi.fn() };
  const repository = createHttpChannelRepository(
    createApiClient({ baseUrl: ORIGIN }),
    logger,
    (url) => {
      const source = new FakeEventSource(url);
      sources.push(source);
      return source;
    },
  );
  return { repository, sources, logger };
}

describe('HTTP channel repository', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('lists the channels', async () => {
    server.use(...createHandlers(ORIGIN));

    const [first] = await setup().repository.list();

    expect(first).toMatchObject({
      id: 1,
      slug: 'traumprinz',
      streamUrl: '/stream/traumprinz',
      current: { title: 'Great Escape' },
    });
  });

  it('passes on channel events and ignores malformed ones', () => {
    const { repository, sources, logger } = setup();
    const onList = vi.fn();
    const onChange = vi.fn();
    const stop = repository.watch(onList, onChange);
    const channel = createMockBackend().channels()[0]!;

    sources[0]!.emit('channels', '[1,2]');
    sources[0]!.emit('channels', '["1"]');
    sources[0]!.emit('channel', JSON.stringify({ ...channel, current: null }));
    sources[0]!.emit('channel', '{');

    expect(sources[0]!.url).toBe(`${ORIGIN}/api/v1/public/events`);
    expect(onChange).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ id: 1, current: null }),
    );
    expect(onList).toHaveBeenCalledExactlyOnceWith([1, 2]);
    expect(logger.warn).toHaveBeenCalledTimes(2);
    stop();
    expect(sources[0]!.closed).toBe(true);
  });

  it('replaces only a source closed for good, with backoff', () => {
    const { repository, sources } = setup();
    const stop = repository.watch(
      () => undefined,
      () => undefined,
    );

    sources[0]!.fail({ forGood: false });
    vi.advanceTimersByTime(60_000);
    expect(sources).toHaveLength(1);

    sources[0]!.fail({ forGood: true });
    sources[0]!.fail({ forGood: true });
    vi.advanceTimersByTime(1000);
    expect(sources).toHaveLength(2);
    sources[1]!.fail({ forGood: true });
    vi.advanceTimersByTime(1999);
    expect(sources).toHaveLength(2);
    vi.advanceTimersByTime(1);
    expect(sources).toHaveLength(3);

    sources[2]!.emit('open');
    sources[2]!.fail({ forGood: true });
    vi.advanceTimersByTime(1000);
    expect(sources).toHaveLength(4);

    sources[3]!.fail({ forGood: true });
    stop();
    vi.advanceTimersByTime(60_000);
    expect(sources).toHaveLength(4);
  });

  it('uses the browser event source by default', () => {
    const created: string[] = [];
    vi.stubGlobal(
      'EventSource',
      class extends FakeEventSource {
        constructor(url: string) {
          super(url);
          created.push(url);
        }
      },
    );
    server.use(http.get(ORIGIN, () => HttpResponse.text('')));

    createHttpChannelRepository(createApiClient({ baseUrl: '' }), createNoopLogger()).watch(
      () => undefined,
      () => undefined,
    )();

    expect(created).toEqual(['/api/v1/public/events']);
  });
});
