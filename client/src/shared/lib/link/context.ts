import { createContext, createElement } from 'react';
import type { ComponentProps, ReactNode } from 'react';

export type LinkProps = ComponentProps<'a'> & { readonly href: string };

/** Renders in-app links; the application replaces the plain anchor with the router's link. */
export const LinkContext = createContext<(props: LinkProps) => ReactNode>((props) =>
  createElement('a', props),
);
