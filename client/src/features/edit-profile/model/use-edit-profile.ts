import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { NameRefusedError, SignedOutError, userKeys, useUserRepository } from '@/entities/user';
import type { Me, Profile, ProfileChange } from '@/entities/user';
import { getErrorMessage } from '@/shared/api';

import { readProfileChange } from './profile-change';

const KNOWN_ERRORS = new Set(['SignedOutError', 'NameRefusedError', 'ProfileRejectedError']);

/** Applies the profile form as one change. */
export function useEditProfile(profile: Profile | undefined): {
  readonly submit: (form: FormData) => void;
  /** Grows with every applied change, so the form can start over. */
  readonly revision: number;
  readonly error: string | undefined;
  readonly dismissError: () => void;
} {
  const repository = useUserRepository();
  const queryClient = useQueryClient();
  const [revision, setRevision] = useState(0);
  const mutation = useMutation({
    mutationKey: ['edit-profile'],
    mutationFn: (change: ProfileChange) => repository.change(change),
    onSuccess: (changed) => {
      queryClient.setQueryData<Me>(userKeys.me(), { status: 'listener', profile: changed });
      queryClient.removeQueries({ queryKey: userKeys.profiles() });
      setRevision((previous) => previous + 1);
    },
    onError: async (error) => {
      if (error instanceof SignedOutError || error instanceof NameRefusedError) {
        await queryClient.invalidateQueries({ queryKey: userKeys.me() });
      }
    },
  });
  const { error } = mutation;
  let message: string | undefined;
  if (error !== null) {
    message = KNOWN_ERRORS.has(error.name) ? error.message : getErrorMessage(error);
  }

  return {
    submit: (form) => {
      const change = profile === undefined ? null : readProfileChange(form, profile.bio);
      if (change !== null && !mutation.isPending) {
        mutation.mutate(change);
      }
    },
    revision,
    error: message,
    dismissError: mutation.reset,
  };
}
