import { useMutation, useQueryClient } from '@tanstack/react-query';

import { NameRefusedError, SignedOutError, userKeys, useUserRepository } from '@/entities/user';
import { getErrorMessage } from '@/shared/api';
import { readStored, writeStored } from '@/shared/lib/storage';

export interface SaveTrack {
  /** Without a track on air, and once it is saved. */
  readonly disabled: boolean;
  readonly save: () => void;
  /** Why saving the track on air failed. */
  readonly error: string | undefined;
}

const KNOWN_ERRORS = new Set(['SignedOutError', 'NameRefusedError', 'PlayGoneError']);

const describe = (error: Error): string =>
  KNOWN_ERRORS.has(error.name) ? error.message : getErrorMessage(error);

/** Where the play saved last on a channel is remembered. */
const savedKey = (username: string | null | undefined, channelId: number): string =>
  `uyeradio:saved:${username ?? ''}:${String(channelId)}`;

/** Saves the track that a channel plays; `save` stays pressed until the track changes. */
export function useSaveTrack({
  username,
  channelId,
  playId,
}: {
  readonly username: string | null | undefined;
  readonly channelId: number;
  readonly playId: string | undefined;
}): SaveTrack {
  const repository = useUserRepository();
  const queryClient = useQueryClient();
  const key = savedKey(username, channelId);
  const mutation = useMutation({
    mutationKey: ['save-track'],
    mutationFn: ({ play }: { play: string; key: string }) => repository.saveTrack(play),
    onSuccess: async (_, saved) => {
      writeStored(saved.key, saved.play);
      await queryClient.invalidateQueries({ queryKey: userKeys.all });
    },
    onError: async (error) => {
      // The account keys and notices follow what the server now says.
      if (error instanceof SignedOutError || error instanceof NameRefusedError) {
        await queryClient.invalidateQueries({ queryKey: userKeys.me() });
      }
    },
  });

  const current = playId !== undefined && mutation.variables?.play === playId;
  const error = current ? mutation.error : null;
  const saved = readStored(key) === playId || (current && error === null);

  return {
    disabled: playId === undefined || saved,
    save: () => {
      if (playId !== undefined) {
        mutation.mutate({ play: playId, key });
      }
    },
    error: error === null ? undefined : describe(error),
  };
}
