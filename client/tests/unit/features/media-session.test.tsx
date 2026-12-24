import { act, renderHook } from '@testing-library/react';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import type { Channel } from '@/entities/channel';
import { createPlayer, PlayerProvider, useMediaSession } from '@/features/play-channel';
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

describe('useMediaSession', () => {
  it('describes the track on air and obeys the media keys', () => {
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
        initialProps: { channels: [CHANNEL] },
        wrapper: ({ children }: { children: ReactNode }) => (
          <PlayerProvider value={player}>{children}</PlayerProvider>
        ),
      },
    );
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

    rerender({ channels: [{ ...CHANNEL, covers: [] }] });
    act(() => {
      handlers.get('stop')!();
    });
    expect(player.getState().status).toBe('stopped');
  });
});
