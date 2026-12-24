import { Link } from '@tanstack/react-router';
import type { ReactNode } from 'react';

import styles from './not-found-page.module.css';

/** Shown for unknown URLs. */
export function NotFoundPage(): ReactNode {
  return (
    <section className={styles.page}>
      <h1 className={styles.title}>Page not found</h1>
      <Link to="/" className={styles.link}>
        Go home
      </Link>
    </section>
  );
}
