import { Button as BaseButton } from '@base-ui/react/button';
import type { ComponentProps, ReactNode } from 'react';

import styles from './button.module.css';

export type ButtonSize = 'short' | 'file' | 'wide';

export interface ButtonProps extends Omit<ComponentProps<typeof BaseButton>, 'className'> {
  /** Fixed width of the profile form controls. */
  readonly width?: ButtonSize | undefined;
  /** Keeps the darker fill of a control that holds a choice. */
  readonly active?: boolean | undefined;
  /** Name of the element in design tests. */
  readonly part?: string | undefined;
}

/** Raised grey key. */
export function Button({ width, active, part, type = 'button', ...props }: ButtonProps): ReactNode {
  return (
    <BaseButton
      {...props}
      type={type}
      data-width={width}
      data-active={active}
      data-part={part}
      className={styles.button}
    />
  );
}
