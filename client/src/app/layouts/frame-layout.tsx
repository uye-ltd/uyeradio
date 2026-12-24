import { Outlet } from '@tanstack/react-router';
import type { ReactNode } from 'react';

import { AppFrame } from './app-frame';

/** `AppFrame` around the matched route; the channel list is empty until the server provides it. */
export function FrameLayout(): ReactNode {
  return (
    <AppFrame channels={[]}>
      <Outlet />
    </AppFrame>
  );
}
