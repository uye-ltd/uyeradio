import { HeadContent, Outlet, useRouterState } from '@tanstack/react-router';
import { lazy, Suspense } from 'react';
import type { ReactNode } from 'react';

import { useChannelFeed, useChannels } from '@/entities/channel';
import { LogOutContext } from '@/entities/user';
import { useLogOut } from '@/features/log-out';
import { useMediaSession } from '@/features/play-channel';
import { LinkContext, PathContext } from '@/shared/lib/link';
import { StationNotices } from '@/widgets/notices';

import { renderRouterLink } from './render-router-link';
import { useLoginError } from './use-login-error';

// Devtools are tree-shaken from production builds.
const Devtools = import.meta.env.DEV ? lazy(() => import('./devtools')) : () => null;

/** Shared by all routes: the live channels, links, the session, notices, and devtools. */
export function RootLayout(): ReactNode {
  useChannelFeed();
  useMediaSession(useChannels().data);
  const path = useRouterState({ select: (state) => state.location.href });
  const { loginError, dismiss } = useLoginError();
  const { logOut, error: logOutError } = useLogOut();

  return (
    <LinkContext value={renderRouterLink}>
      <PathContext value={path}>
        <LogOutContext
          value={() => {
            logOut();
          }}
        >
          {/* React hoists the route's <title> into <head>. */}
          <HeadContent />
          <Outlet />
          <StationNotices
            loginError={loginError}
            onDismissLoginError={dismiss}
            logOutError={logOutError}
          />
          <Suspense>
            <Devtools />
          </Suspense>
        </LogOutContext>
      </PathContext>
    </LinkContext>
  );
}
