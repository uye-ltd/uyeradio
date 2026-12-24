import type { ReactNode } from 'react';

import { Button } from '../button';

import styles from './notice.module.css';

export interface NoticeProps {
  readonly message: string;
  /** Keys that act on the message. */
  readonly children?: ReactNode;
  readonly onDismiss?: (() => void) | undefined;
}

/** A message over the page that leaves the layout as it is. */
export function Notice({ message, children, onDismiss }: NoticeProps): ReactNode {
  return (
    <div role="alert" className={styles.notice}>
      <p className={styles.message}>{message}</p>
      {children}
      {onDismiss !== undefined && <Button onClick={onDismiss}>ok</Button>}
    </div>
  );
}

/** Stacks the notices at the top of the screen. */
export function NoticeArea({ children }: { readonly children: ReactNode }): ReactNode {
  return <div className={styles.area}>{children}</div>;
}
