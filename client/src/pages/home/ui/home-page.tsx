import type { ReactNode } from 'react';

import { SessionLinks } from '@/entities/user';
import type { Session } from '@/entities/user';
import { ButtonRow, Column, HeroArt, HeroBackdrop, InfoBlock, Stage } from '@/shared/ui';

import styles from './home-page.module.css';

/** About the station. */
export function HomePage({ session }: { readonly session: Session | null | undefined }): ReactNode {
  return (
    <Stage>
      <Column
        side="right"
        actions={
          <ButtonRow>
            <SessionLinks session={session} />
          </ButtonRow>
        }
        bottom={
          <ul className={styles.logo}>
            <li className={styles.beauty} data-part="logo-1">
              Beauty.
            </li>
            <li className={styles.audacity} data-part="logo-2">
              Audacity.
            </li>
            <li className={styles.luck} data-part="logo-3">
              Luck.
            </li>
            <li className={styles.uyebar} data-part="logo-4">
              &gt;UYEBAR.
            </li>
          </ul>
        }
      />
      <Column
        side="left"
        top={
          <InfoBlock>
            <h1 className={styles.hidden}>About Uyebar Radio</h1>
            <p data-part="lead-1">The best fucking sound you&apos;ll hear tonight.</p>
            <p data-part="lead-2">24/7 rotation. Mundane digging in music collections.</p>
          </InfoBlock>
        }
        bottom={<HeroArt />}
      />
      <HeroBackdrop />
    </Stage>
  );
}
