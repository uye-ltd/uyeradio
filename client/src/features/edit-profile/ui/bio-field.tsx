import { useId } from 'react';
import type { ReactNode } from 'react';

import styles from './bio-field.module.css';

/** The listener's name and an editable bio. */
export function BioField({
  username,
  bio,
}: {
  readonly username: string;
  readonly bio: string;
}): ReactNode {
  const label = useId();
  return (
    <>
      <p className={styles.label} id={label} data-part="bio-label">
        @{username} bio:
      </p>
      <p>
        <textarea
          name="bio"
          aria-labelledby={label}
          className={styles.input}
          data-part="bio"
          maxLength={140}
          rows={6}
          cols={26}
          defaultValue={bio}
        />
      </p>
    </>
  );
}
