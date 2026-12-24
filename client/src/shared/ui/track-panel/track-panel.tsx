import type { ReactNode } from 'react';

import styles from './track-panel.module.css';

/** Scrolling square list of tracks at the right edge of a column. */
export function TrackPanel({ children }: { readonly children: ReactNode }): ReactNode {
  return (
    <div className={styles.panel}>
      <div className={styles.content} data-part="tracks">
        {children}
      </div>
    </div>
  );
}
