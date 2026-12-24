import { useQuery } from '@tanstack/react-query';

import { userQueries } from './queries';
import { useUserRepository } from './repository-context';
import type { Session } from './user';

/** Reads who the visitor is. */
export function useMe() {
  return useQuery(userQueries.me(useUserRepository()));
}

/**
 * The session for the account keys: undefined while unknown, null for a visitor, also when the
 * server cannot tell.
 */
export function useSession(): Session | null | undefined {
  const { data, isError } = useMe();
  if (data === undefined) {
    return isError ? null : undefined;
  }
  if (data.status === 'anonymous') {
    return null;
  }
  return { username: data.status === 'listener' ? data.profile.username : null };
}
