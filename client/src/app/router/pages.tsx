import { useParams } from '@tanstack/react-router';
import type { ReactNode } from 'react';

import { ChannelPage } from '@/pages/channel';
import { HomePage } from '@/pages/home';
import { NotFoundPage } from '@/pages/not-found';
import { ProfilePage } from '@/pages/profile';
import { ProfileEditPage } from '@/pages/profile-edit';
import { WelcomePage } from '@/pages/welcome';

/*
 * Route screens without data: a visitor and an empty channel list, until the server's channels,
 * session, and profiles are wired in.
 */

export function WelcomeRoute(): ReactNode {
  return <WelcomePage channels={[]} session={null} />;
}

export function HomeRoute(): ReactNode {
  return <HomePage session={null} />;
}

export function ChannelRoute(): ReactNode {
  const { channelId } = useParams({ from: '/frame/channel/$channelId' });
  return /^[1-9]\d*$/.test(channelId) ? (
    <ChannelPage
      channelId={Number(channelId)}
      channel={null}
      session={null}
      player={{ playing: false, volume: 1 }}
      save={{ disabled: false }}
    />
  ) : (
    <NotFoundPage />
  );
}

export function ProfileRoute(): ReactNode {
  const { username } = useParams({ from: '/frame/user/$username' });
  return <ProfilePage username={username} session={null} profile={null} />;
}

export function ProfileEditRoute(): ReactNode {
  return <ProfileEditPage profile={null} />;
}

export function NotFoundRoute(): ReactNode {
  return <NotFoundPage />;
}
