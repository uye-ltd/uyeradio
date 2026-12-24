import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';

import type { Channel } from './channel';
import { channelKeys, channelQueries } from './queries';
import { useChannelRepository } from './repository-context';

/** Reads the channels with what they play. */
export function useChannels() {
  return useQuery(channelQueries.list(useChannelRepository()));
}

/** Applies the live changes to the channel list; call it once, above the pages. */
export function useChannelFeed(): void {
  const repository = useChannelRepository();
  const queryClient = useQueryClient();
  // Watching starts after the list arrived, so an older list cannot overwrite a newer event.
  const loaded = useChannels().data !== undefined;

  useEffect(() => {
    if (!loaded) {
      return undefined;
    }
    return repository.watch((changed) => {
      queryClient.setQueryData<readonly Channel[]>(channelKeys.list(), (channels) =>
        channels?.map((channel) => (channel.id === changed.id ? changed : channel)),
      );
    });
  }, [repository, queryClient, loaded]);
}
