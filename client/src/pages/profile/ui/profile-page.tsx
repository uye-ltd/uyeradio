import type { ReactNode } from 'react';

import { SessionLinks } from '@/entities/user';
import type { Profile, SavedTrack, Session } from '@/entities/user';
import {
  BackCovers,
  ButtonRow,
  Column,
  FrontCover,
  InfoBlock,
  Stage,
  TrackPanel,
} from '@/shared/ui';

import styles from './profile-page.module.css';

export interface ProfilePageProps {
  readonly username: string;
  readonly session: Session | null | undefined;
  /** Null until it arrives. */
  readonly profile: Profile | null;
}

function TrackList({ tracks }: { readonly tracks: readonly SavedTrack[] }): ReactNode {
  return (
    <ul aria-label="Saved tracks">
      {tracks.map((track, index) => (
        <li key={track.id} data-part={`track-${String(index + 1)}`}>
          {track.title} - {track.artist}
          <br />
          <span className={styles.meta} data-part={`track-${String(index + 1)}-meta`}>
            {track.year} - {track.album}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** A listener's name, bio, avatars, and saved tracks. */
export function ProfilePage({ username, session, profile }: ProfilePageProps): ReactNode {
  const { bio, avatars, tracks } = profile ?? { bio: '', avatars: [], tracks: [] };
  const [avatar, previous, earlier] = avatars;
  return (
    <Stage>
      <BackCovers color="red" mid={previous} back={earlier} />
      <Column
        side="left"
        top={
          <InfoBlock>
            <h1 className={styles.name} data-part="username">
              @{username}
            </h1>
            <p className={styles.bio} data-part="bio">
              {bio}
            </p>
          </InfoBlock>
        }
        bottom={<FrontCover color="red" dim="strong" src={avatar} alt={`Avatar of ${username}`} />}
      />
      <Column
        side="right"
        actions={
          <ButtonRow>
            <SessionLinks session={session} ownProfile={session?.username === username} />
          </ButtonRow>
        }
        bottom={
          <TrackPanel>
            <TrackList tracks={tracks} />
          </TrackPanel>
        }
      />
    </Stage>
  );
}
