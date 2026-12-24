import { QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';

import { ChannelRepositoryProvider } from '@/entities/channel';
import { UserRepositoryProvider } from '@/entities/user';
import { PlayerProvider } from '@/features/play-channel';
import { LoggerProvider } from '@/shared/lib/logger';

import type { AppDependencies } from './dependencies';

/** Provides application dependencies to the component tree. */
export function AppProviders({
  dependencies,
  children,
}: {
  readonly dependencies: AppDependencies;
  readonly children: ReactNode;
}): ReactNode {
  return (
    <QueryClientProvider client={dependencies.queryClient}>
      <LoggerProvider value={dependencies.logger}>
        <ChannelRepositoryProvider value={dependencies.channelRepository}>
          <UserRepositoryProvider value={dependencies.userRepository}>
            <PlayerProvider value={dependencies.player}>{children}</PlayerProvider>
          </UserRepositoryProvider>
        </ChannelRepositoryProvider>
      </LoggerProvider>
    </QueryClientProvider>
  );
}
