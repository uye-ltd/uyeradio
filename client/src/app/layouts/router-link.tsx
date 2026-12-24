import { Link } from '@tanstack/react-router';
import type { ReactNode } from 'react';

import type { LinkProps } from '@/shared/lib/link';

/** `AppLink` implementation backed by the router. */
export function RouterLink({ href, ...props }: LinkProps): ReactNode {
  return <Link {...props} to={href} />;
}
