import type { ReactNode } from 'react';

import styles from './spinner.module.css';

/** Loading indicator announced to assistive technology. */
export function Spinner({ label = 'Loading' }: { readonly label?: string }): ReactNode {
  return (
    <span role="status" className={styles.spinner}>
      <span className={styles.visuallyHidden}>{label}</span>
    </span>
  );
}
