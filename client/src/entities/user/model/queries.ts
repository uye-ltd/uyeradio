import { queryOptions } from '@tanstack/react-query';

import type { UserRepository } from './repository';

/** Query keys of the visitor and of the profiles. */
export const userKeys = {
  all: ['users'] as const,
  me: () => [...userKeys.all, 'me'] as const,
  profiles: () => [...userKeys.all, 'profile'] as const,
  profile: (username: string) => [...userKeys.profiles(), username] as const,
};

/** Query options for the visitor and the profiles. */
export const userQueries = {
  me: (repository: UserRepository) =>
    queryOptions({ queryKey: userKeys.me(), queryFn: () => repository.me() }),
  profile: (repository: UserRepository, username: string) =>
    queryOptions({
      queryKey: userKeys.profile(username),
      queryFn: () => repository.profile(username),
    }),
};
