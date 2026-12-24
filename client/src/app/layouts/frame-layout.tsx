import { Outlet, useRouterState } from '@tanstack/react-router';
import { useState } from 'react';
import type { ReactNode } from 'react';

import { useChannels } from '@/entities/channel';

import { AppFrame } from './app-frame';
import { MissingContext } from './missing-context';

/**
 * `AppFrame` around the matched route, or `notFound` in place of both when the route reports that
 * its subject does not exist.
 */
export function FrameLayout({ notFound }: { readonly notFound: ReactNode }): ReactNode {
  const { data: channels = [] } = useChannels();
  const path = useRouterState({ select: (state) => state.location.pathname });
  const [missing, setMissing] = useState<string>();
  if (missing !== undefined && missing !== path) {
    setMissing(undefined);
  }
  if (missing === path) {
    return notFound;
  }
  return (
    <MissingContext value={setMissing}>
      <AppFrame channels={channels}>
        <Outlet />
      </AppFrame>
    </MissingContext>
  );
}
