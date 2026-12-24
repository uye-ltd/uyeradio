import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import type { Channel } from '@/entities/channel';
import { createPlayer, PlayerProvider, useMediaSession } from '@/features/play-channel';
import { APP_NAME } from '@/shared/config';
import { FakeAudio } from '@tests/support/audio';

const CHANNEL: Channel = {
  id: 1,
  slug: 'blue',
  streamUrl: '/stream/blue',
  color: 'blue',
  tags: [],
  current: { playId: 'p', artist: 'A', title: 'T', album: 'B', year: '', label: '' },
  covers: ['/covers/1.webp'],
};

const SILENT: Channel = {
  ...CHANNEL,
  id: 2,
  slug: 'red',
  streamUrl: '/stream/red',
  current: null,
  covers: [],
};

/** Renders the hook with a player and a fake of the system's media controls. */
function setUp() {
  const handlers = new Map<string, () => void>();
  const session = {
    metadata: null as unknown,
    playbackState: 'none',
    setActionHandler: (action: string, handler: () => void) => {
      handlers.set(action, handler);
    },
  };
  vi.stubGlobal('navigator', { mediaSession: session });
  vi.stubGlobal('MediaMetadata', function MediaMetadata(init: object) {
    return { ...init };
  });
  const player = createPlayer(() => new FakeAudio());
  const { rerender } = renderHook(
    ({ channels }) => {
      useMediaSession(channels);
    },
    {
      initialProps: { channels: [CHANNEL, SILENT] },
      wrapper: ({ children }: { children: ReactNode }) => (
        <PlayerProvider value={player}>{children}</PlayerProvider>
      ),
    },
  );
  return { handlers, player, rerender, session };
}

describe('useMediaSession', () => {
  it('names the channel when it has no track on air', () => {
    const { player, rerender, session } = setUp();
    act(() => {
      player.play(CHANNEL);
    });
    expect(session.metadata).toMatchObject({ title: 'T' });

    act(() => {
      player.play(SILENT);
    });
    expect(session.metadata).toEqual({
      title: 'CHANNEL 2',
      artist: APP_NAME,
      album: '',
      artwork: [],
    });

    act(() => {
      player.play(CHANNEL);
    });
    rerender({ channels: [{ ...CHANNEL, current: null }, SILENT] });
    expect(session.metadata).toMatchObject({ title: 'CHANNEL 1', artist: APP_NAME });
  });

  it('describes the track on air and obeys the media keys', () => {
    const { handlers, player, rerender, session } = setUp();
    expect(session.metadata).toBeNull();

    act(() => {
      player.play(CHANNEL);
    });
    expect(session.playbackState).toBe('playing');
    expect(session.metadata).toMatchObject({
      title: 'T',
      artist: 'A',
      album: 'B',
      artwork: [{ src: `${window.location.origin}/covers/1.webp` }],
    });
    act(() => {
      handlers.get('pause')!();
    });
    expect(session.playbackState).toBe('paused');
    act(() => {
      handlers.get('play')!();
    });
    expect(player.getState().status).toBe('connecting');

    rerender({ channels: [{ ...CHANNEL, covers: [] }, SILENT] });
    act(() => {
      handlers.get('stop')!();
    });
    expect(player.getState().status).toBe('stopped');
  });
});
