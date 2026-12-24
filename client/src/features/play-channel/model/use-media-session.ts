import { useEffect } from 'react';

import type { Channel } from '@/entities/channel';
import { APP_NAME } from '@/shared/config';

import { usePlayer } from './player-context';

/** Shows the track on air, or else the channel, in the system's media controls and obeys their keys. */
export function useMediaSession(channels: readonly Channel[] | undefined): void {
  const { player, state } = usePlayer();
  const current = channels?.find((channel) => channel.id === state.channelId);
  const id = current?.id;
  const track = current?.current;
  const cover = current?.covers[0];
  const chosen = state.channelId !== null;
  const playing = state.status !== 'stopped';

  useEffect(() => {
    if (!('mediaSession' in navigator) || !chosen) {
      return;
    }
    navigator.mediaSession.setActionHandler('play', () => {
      player.play();
    });
    navigator.mediaSession.setActionHandler('pause', player.stop);
    navigator.mediaSession.setActionHandler('stop', player.stop);
    navigator.mediaSession.playbackState = playing ? 'playing' : 'paused';
  }, [player, chosen, playing]);

  useEffect(() => {
    if (!('mediaSession' in navigator) || id === undefined) {
      return;
    }
    navigator.mediaSession.metadata = new MediaMetadata({
      title: track ? track.title : `CHANNEL ${String(id)}`,
      artist: track ? track.artist : APP_NAME,
      album: track ? track.album : '',
      artwork:
        cover === undefined
          ? []
          : [
              {
                src: new URL(cover, window.location.href).href,
                sizes: '600x600',
                type: 'image/webp',
              },
            ],
    });
  }, [id, track, cover]);
}
