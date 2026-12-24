import type { ReactNode } from 'react';

import type { NowPlaying } from '@/entities/channel';

import styles from './channel-page.module.css';

/** Tags of the track on air. */
export function NowPlayingText({ track }: { readonly track: NowPlaying | null }): ReactNode {
  return (
    <p className={styles.song} data-part="song" aria-live="polite">
      {track !== null && (
        <>
          {track.artist}
          <br />
          {track.title}
          <br />
          <br />
          {track.year} -- {track.album}
          <br />
          <br />[{track.label}]
        </>
      )}
    </p>
  );
}
