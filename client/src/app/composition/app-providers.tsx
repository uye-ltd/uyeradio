import { QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';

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
      <LoggerProvider value={dependencies.logger}>{children}</LoggerProvider>
    </QueryClientProvider>
  );
}
