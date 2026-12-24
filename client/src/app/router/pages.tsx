import { useState } from 'react';
import type { ReactNode } from 'react';

import { useChannels } from '@/entities/channel';
import { useSession } from '@/entities/user';
import { HomePage } from '@/pages/home';
import { NotFoundPage } from '@/pages/not-found';
import { WelcomePage } from '@/pages/welcome';

export function WelcomeRoute(): ReactNode {
  const { data: channels = [] } = useChannels();
  return <WelcomePage channels={channels} session={useSession()} />;
}

export function HomeRoute(): ReactNode {
  return <HomePage session={useSession()} />;
}

/** 404 that offers a random channel, as the original does. */
export function NotFoundRoute(): ReactNode {
  const { data: channels = [] } = useChannels();
  const [choice] = useState(() => Math.random());
  const channel = channels[Math.floor(choice * channels.length)];
  return <NotFoundPage {...(channel ? { elsewhere: `/channel/${String(channel.id)}` } : {})} />;
}
