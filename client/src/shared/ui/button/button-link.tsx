import type { ReactNode } from 'react';

import { AppLink } from '@/shared/lib/link';

import type { ButtonSize } from './button';

import styles from './button.module.css';

export interface ButtonLinkProps {
  readonly href: string;
  readonly children: ReactNode;
  readonly width?: ButtonSize | undefined;
  /** Loads the address from the server instead of routing inside the application. */
  readonly reload?: boolean | undefined;
  readonly part?: string | undefined;
}

/** Link that looks like a `Button`. */
export function ButtonLink({ href, children, width, reload, part }: ButtonLinkProps): ReactNode {
  const Anchor = reload === true ? 'a' : AppLink;
  return (
    <Anchor href={href} className={styles.button} data-width={width} data-part={part}>
      {children}
    </Anchor>
  );
}
