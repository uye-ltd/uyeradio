import { createElement } from 'react';
import type { ReactNode } from 'react';

import type { LinkProps } from '@/shared/lib/link';

import { RouterLink } from './router-link';

/** `LinkContext` value of the application. */
export const renderRouterLink = (props: LinkProps): ReactNode => createElement(RouterLink, props);
