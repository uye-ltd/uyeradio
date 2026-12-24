import { HeadContent, Outlet } from '@tanstack/react-router';
import { lazy, Suspense } from 'react';
import type { ReactNode } from 'react';

import styles from './root-layout.module.css';

// Devtools are tree-shaken from production builds.
const Devtools = import.meta.env.DEV ? lazy(() => import('./devtools')) : () => null;

/** Page frame shared by all routes. */
export function RootLayout(): ReactNode {
  return (
    <div className={styles.shell}>
      {/* React hoists the route's <title> into <head>. */}
      <HeadContent />
      <main className={styles.main}>
        <Outlet />
      </main>
      <Suspense>
        <Devtools />
      </Suspense>
    </div>
  );
}
