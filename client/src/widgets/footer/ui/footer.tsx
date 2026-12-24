import type { ReactNode } from 'react';

import styles from './footer.module.css';

/** Line at the bottom of the radio pages. */
export function Footer(): ReactNode {
  return (
    <footer className={styles.footer} data-part="footer">
      <span data-part="footer-text">Powered by Uyebar Technologies®. 2021</span>
    </footer>
  );
}
