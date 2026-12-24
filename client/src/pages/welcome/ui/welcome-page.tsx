import type { ReactNode } from 'react';

import { SessionLinks } from '@/entities/user';
import type { Session } from '@/entities/user';
import { APP_NAME } from '@/shared/config';
import { AppLink } from '@/shared/lib/link';
import { ButtonRow, CenteredScreen } from '@/shared/ui';

import styles from './welcome-page.module.css';

export interface WelcomePageProps {
  readonly channels: readonly { readonly id: number }[];
  readonly session: Session | null | undefined;
}

/** Title screen at `/`. */
export function WelcomePage({ channels, session }: WelcomePageProps): ReactNode {
  return (
    <CenteredScreen>
      <h1 className={styles.title} data-part="title">
        <AppLink href="/home" className={styles.link} data-part="title-link">
          {APP_NAME}
        </AppLink>
      </h1>
      <ButtonRow variant="centered">
        <SessionLinks session={session} />
      </ButtonRow>
      <ul className={styles.list}>
        {channels.map((channel) => (
          <li key={channel.id}>
            <AppLink
              href={`/channel/${String(channel.id)}`}
              className={styles.link}
              data-part={`link-${String(channel.id)}`}
            >
              CHANNEL {channel.id}
            </AppLink>
          </li>
        ))}
      </ul>
    </CenteredScreen>
  );
}
