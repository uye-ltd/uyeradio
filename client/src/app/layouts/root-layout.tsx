import { HeadContent, Outlet } from '@tanstack/react-router';
import { lazy, Suspense } from 'react';
import type { ReactNode } from 'react';

import { LinkContext } from '@/shared/lib/link';

import { renderRouterLink } from './render-router-link';

// Devtools are tree-shaken from production builds.
const Devtools = import.meta.env.DEV ? lazy(() => import('./devtools')) : () => null;

/** Shared by all routes: links, the document head, and devtools. */
export function RootLayout(): ReactNode {
  return (
    <LinkContext value={renderRouterLink}>
      {/* React hoists the route's <title> into <head>. */}
      <HeadContent />
      <Outlet />
      <Suspense>
        <Devtools />
      </Suspense>
    </LinkContext>
  );
}
