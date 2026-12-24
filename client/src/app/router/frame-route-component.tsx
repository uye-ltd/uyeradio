import type { ReactNode } from 'react';

import { FrameLayout } from '../layouts/frame-layout';

import { NotFoundRoute } from './pages';

/** The frame of the radio pages with its 404. */
export function FrameRoute(): ReactNode {
  return <FrameLayout notFound={<NotFoundRoute />} />;
}
