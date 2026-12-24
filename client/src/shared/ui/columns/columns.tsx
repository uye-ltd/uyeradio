import type { ReactNode } from 'react';

import styles from './columns.module.css';

export interface ColumnProps {
  /** `left` holds the information and the cover, `right` the controls. */
  readonly side: 'left' | 'right';
  readonly top?: ReactNode;
  readonly actions?: ReactNode;
  readonly bottom?: ReactNode;
}

/** One of the two columns of a radio page: a header, a row of actions, and a bottom square. */
export function Column({ side, top, actions, bottom }: ColumnProps): ReactNode {
  return (
    <div className={side === 'left' ? styles.background : styles.foreground}>
      <div className={styles.column} data-side={side}>
        <div className={styles.wrapper}>
          <div className={styles.top}>{top}</div>
          <div className={styles.actions}>{actions}</div>
          <div className={styles.middle} />
          <div className={styles.bottom}>{bottom}</div>
        </div>
      </div>
    </div>
  );
}

/** Narrow right-aligned block of text above the cover. */
export function InfoBlock({ children }: { readonly children: ReactNode }): ReactNode {
  return (
    <div className={styles.info} data-part="info">
      {children}
    </div>
  );
}

/** The page area to the right of the sidebar. */
export function Stage({ children }: { readonly children: ReactNode }): ReactNode {
  return <main className={styles.stage}>{children}</main>;
}
