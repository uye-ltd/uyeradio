import type { ReactNode } from 'react';

import { AppLink } from '@/shared/lib/link';
import { CenteredScreen } from '@/shared/ui';

import styles from './not-found-page.module.css';

/** Shown for unknown URLs. */
export function NotFoundPage({
  elsewhere = '/home',
}: {
  /** Where the offered link leads. */
  readonly elsewhere?: string;
}): ReactNode {
  return (
    <CenteredScreen variant="lost">
      <h1 className={styles.title} data-part="title">
        404 NOT FOUND
      </h1>
      <p data-part="text">
        This page does not exist. Go{' '}
        <AppLink href={elsewhere} className={styles.link} data-part="text-link">
          somewhere else
        </AppLink>
      </p>
    </CenteredScreen>
  );
}
