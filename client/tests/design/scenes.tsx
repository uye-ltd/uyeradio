import { useState } from 'react';
import type { ReactNode } from 'react';

import { AppFrame } from '@/app/layouts/app-frame';
import { ChannelPage } from '@/pages/channel';
import { HomePage } from '@/pages/home';
import { NotFoundPage } from '@/pages/not-found';
import { ProfilePage } from '@/pages/profile';
import { ProfileEditPage } from '@/pages/profile-edit';
import { WelcomePage } from '@/pages/welcome';

import { CHANNELS, PROFILE, TITLE_CHANNELS } from './sample';

/** Keeps the sample tags in order, as the baseline has them. */
const inOrder = (): number => 0;

function Channel({ id, signedIn }: { readonly id: number; readonly signedIn: boolean }): ReactNode {
  const [playing, setPlaying] = useState(false);
  const [saved, setSaved] = useState(false);
  const [volume, setVolume] = useState(1);
  return (
    <ChannelPage
      channelId={id}
      channel={CHANNELS.find((channel) => channel.id === id) ?? null}
      random={inOrder}
      session={sessionOf(signedIn)}
      player={{
        playing,
        volume,
        onToggle: () => {
          setPlaying(!playing);
        },
        onVolumeChange: setVolume,
      }}
      save={{
        disabled: saved,
        onSave: () => {
          setSaved(true);
        },
      }}
    />
  );
}

function framed(page: ReactNode): ReactNode {
  return (
    <AppFrame channels={CHANNELS} random={inOrder}>
      {page}
    </AppFrame>
  );
}

type Page = (signedIn: boolean) => ReactNode;

const sessionOf = (signedIn: boolean) => (signedIn ? { username: PROFILE.username } : null);

const PAGES: Readonly<Record<string, Page>> = {
  index: (signedIn) => <WelcomePage channels={TITLE_CHANNELS} session={sessionOf(signedIn)} />,
  home: (signedIn) => framed(<HomePage session={sessionOf(signedIn)} />),
  channel1: (signedIn) => framed(<Channel id={1} signedIn={signedIn} />),
  channel2: (signedIn) => framed(<Channel id={2} signedIn={signedIn} />),
  profile: (signedIn) =>
    framed(
      <ProfilePage username={PROFILE.username} session={sessionOf(signedIn)} profile={PROFILE} />,
    ),
  profile_edit: () => framed(<ProfileEditPage profile={PROFILE} />),
  notfound: () => <NotFoundPage />,
};

/** A page with sample data; `scene` is `<page>-<anon|user>`. */
export function Scene({ scene }: { readonly scene: string }): ReactNode {
  const [page = '', visitor] = scene.split('-');
  return PAGES[page]?.(visitor === 'user') ?? null;
}
