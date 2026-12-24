import type { ReactNode } from 'react';

import type { Profile } from '@/entities/user';
import { AvatarControls, BioField, TrackDeletionList } from '@/features/edit-profile';
import { BackCovers, Column, FrontCover, InfoBlock, Stage, TrackPanel } from '@/shared/ui';

import styles from './profile-edit-page.module.css';

export interface ProfileEditPageProps {
  /** Null until it arrives. */
  readonly profile: Profile | null;
  /** Receives the fields of the whole form on `apply`. */
  readonly onSubmit?: ((form: FormData) => void) | undefined;
}

/** The `__edit` form: bio, a new avatar, and tracks to delete, applied at once. */
export function ProfileEditPage({ profile, onSubmit }: ProfileEditPageProps): ReactNode {
  if (profile === null) {
    return <Stage>{null}</Stage>;
  }
  const [avatar, previous, earlier] = profile.avatars;
  return (
    <Stage>
      <form
        aria-label="Edit profile"
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit?.(new FormData(event.currentTarget));
        }}
      >
        <BackCovers color="red" mid={previous} back={earlier} />
        <Column
          side="left"
          top={
            <div className={styles.info}>
              <InfoBlock>
                <BioField username={profile.username} bio={profile.bio} />
              </InfoBlock>
            </div>
          }
          bottom={<FrontCover color="red" dim="strong" src={avatar} alt="Your avatar" />}
        />
        <Column
          side="right"
          actions={<AvatarControls cancelHref={`/user/${encodeURIComponent(profile.username)}`} />}
          bottom={
            <TrackPanel>
              <TrackDeletionList tracks={profile.tracks} />
            </TrackPanel>
          }
        />
      </form>
    </Stage>
  );
}
