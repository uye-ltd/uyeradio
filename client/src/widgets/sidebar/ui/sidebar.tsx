import type { ReactNode } from 'react';

import { TagLine } from '@/entities/channel';
import type { Channel } from '@/entities/channel';
import { AppLink } from '@/shared/lib/link';

import styles from './sidebar.module.css';

export interface SidebarProps {
  readonly channels: readonly Channel[];
  readonly random?: (() => number) | undefined;
}

/** Channel menu with a few tags of each channel. */
export function Sidebar({ channels, random }: SidebarProps): ReactNode {
  return (
    <nav aria-label="Channels" className={styles.sidebar} data-part="sidebar">
      {channels.map((channel) => (
        <AppLink
          key={channel.id}
          href={`/channel/${String(channel.id)}`}
          className={styles.link}
          data-part={`sidebar-link-${String(channel.id)}`}
        >
          CHANNEL {channel.id}{' '}
          <span className={styles.tags} data-part={`sidebar-tags-${String(channel.id)}`}>
            (<TagLine tags={channel.tags} count={6} random={random} />)
          </span>
        </AppLink>
      ))}
    </nav>
  );
}
