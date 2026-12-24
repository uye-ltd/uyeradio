import { use } from 'react';
import type { ReactNode } from 'react';

import { LinkContext } from './context';
import type { LinkProps } from './context';

/** Link to a page of the application. */
export function AppLink(props: LinkProps): ReactNode {
  const renderLink = use(LinkContext);
  return renderLink(props);
}
