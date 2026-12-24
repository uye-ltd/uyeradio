import type { ReactNode } from 'react';

import type { SavedTrack } from '@/entities/user';

import styles from './track-deletion-list.module.css';

/** Saved tracks, each with a `del` mark that removes it when the form is submitted. */
export function TrackDeletionList({
  tracks,
}: {
  readonly tracks: readonly SavedTrack[];
}): ReactNode {
  return tracks.map((track, index) => (
    <label key={track.id} className={styles.item} data-part={`track-${String(index + 1)}`}>
      <span className={styles.text}>
        {track.title} - {track.artist}
        <span className={styles.meta}>
          {track.year} - {track.album}
        </span>
        <input type="checkbox" name="delete_track_ids" value={track.id} className={styles.check} />
      </span>
      <span className={styles.side}>
        <span className={styles.mark} data-part={`track-${String(index + 1)}-del`}>
          del
        </span>
      </span>
    </label>
  ));
}
