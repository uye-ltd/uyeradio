import type { ReactNode } from 'react';

import styles from './centered-screen.module.css';

/** Full black screen with its content in the middle. */
export function CenteredScreen({
  children,
  variant = 'title',
}: {
  readonly children: ReactNode;
  /** `lost` is the typography of the not-found screen. */
  readonly variant?: 'title' | 'lost';
}): ReactNode {
  return (
    <main className={styles.screen} data-variant={variant}>
      <div className={styles.content}>{children}</div>
    </main>
  );
}
