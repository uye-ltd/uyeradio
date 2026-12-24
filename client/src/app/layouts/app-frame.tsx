import type { ReactNode } from 'react';

import type { Channel } from '@/entities/channel';
import { Footer } from '@/widgets/footer';
import { Sidebar } from '@/widgets/sidebar';

/** Channel menu and footer around a radio page. */
export function AppFrame({
  channels,
  random,
  children,
}: {
  readonly channels: readonly Channel[];
  readonly random?: (() => number) | undefined;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <>
      <Sidebar channels={channels} random={random} />
      {children}
      <Footer />
    </>
  );
}
