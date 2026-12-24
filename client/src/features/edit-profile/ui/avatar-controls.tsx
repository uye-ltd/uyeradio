import { useRef, useState } from 'react';
import type { ReactNode } from 'react';

import { Button, ButtonLink, ButtonRow } from '@/shared/ui';

import styles from './avatar-controls.module.css';

export interface AvatarControlsProps {
  /** Where `cancel` leads. */
  readonly cancelHref: string;
}

/**
 * Picks a new avatar by library number or from a file, whichever was chosen last, next to the
 * buttons that submit or leave the form.
 */
export function AvatarControls({ cancelHref }: AvatarControlsProps): ReactNode {
  const fileInput = useRef<HTMLInputElement>(null);
  const [number, setNumber] = useState('0');
  const [hasFile, setHasFile] = useState(false);

  const chooseNumber = (value: string): void => {
    setNumber(value.slice(0, 3));
    if (Number(value) !== 0 && fileInput.current !== null) {
      fileInput.current.value = '';
      setHasFile(false);
    }
  };
  const chooseFile = (files: FileList | null): void => {
    const chosen = (files?.length ?? 0) > 0;
    setHasFile(chosen);
    if (chosen) {
      setNumber('0');
    }
  };

  return (
    <ButtonRow variant="form">
      <input
        type="number"
        name="avatar_number"
        aria-label="avatar number"
        className={styles.number}
        data-active={Number(number) !== 0}
        data-part="number"
        min={0}
        max={999}
        value={number}
        onChange={(event) => {
          chooseNumber(event.target.value);
        }}
      />
      <Button width="file" part="file" active={hasFile} onClick={() => fileInput.current?.click()}>
        file
      </Button>
      <input
        ref={fileInput}
        type="file"
        name="avatar_file"
        aria-label="avatar file"
        accept=".jpg,.jpeg,.png"
        hidden
        onChange={(event) => {
          chooseFile(event.target.files);
        }}
      />
      <Button type="submit" width="wide" part="apply">
        apply
      </Button>
      <ButtonLink href={cancelHref} width="wide" part="cancel">
        cancel
      </ButtonLink>
    </ButtonRow>
  );
}
