import type { ReactNode } from 'react';

import styles from './button-row.module.css';

export interface ButtonRowProps {
  readonly children: ReactNode;
  /** `bar` is the row of the radio pages, `form` the profile form, `centered` the title screen. */
  readonly variant?: 'bar' | 'form' | 'centered';
  /** Content of the fixed slot at the end of a `bar` row. */
  readonly end?: ReactNode;
}

/** Row of `Button`s and `ButtonLink`s. */
export function ButtonRow({ children, variant = 'bar', end }: ButtonRowProps): ReactNode {
  return (
    <div className={styles.row} data-variant={variant} data-part="buttons">
      {children}
      {variant === 'bar' && (
        <div className={styles.end} data-part="volume">
          {end}
        </div>
      )}
    </div>
  );
}
