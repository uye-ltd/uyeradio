import { useMutation } from '@tanstack/react-query';

import { useUserRepository } from '@/entities/user';
import { getErrorMessage } from '@/shared/api';

/** Ends the session and loads the application anew, or goes to `then`. */
export function useLogOut(): {
  readonly logOut: (then?: string) => void;
  readonly error: string | undefined;
} {
  const repository = useUserRepository();
  const mutation = useMutation({
    mutationKey: ['log-out'],
    mutationFn: async (then: string | undefined) => {
      await repository.logOut();
      return then;
    },
    onSuccess: (then) => {
      if (then === undefined) {
        window.location.reload();
      } else {
        window.location.assign(then);
      }
    },
  });
  return {
    logOut: mutation.mutate,
    error: mutation.isError ? getErrorMessage(mutation.error) : undefined,
  };
}
