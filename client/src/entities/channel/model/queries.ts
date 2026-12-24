import { queryOptions } from '@tanstack/react-query';

import type { ChannelRepository } from './repository';

/** Query keys of the channels. */
export const channelKeys = {
  list: () => ['channels'] as const,
};

/** Query options for the channels; the feed keeps the data current after the first load. */
export const channelQueries = {
  list: (repository: ChannelRepository) =>
    queryOptions({
      queryKey: channelKeys.list(),
      queryFn: () => repository.list(),
      staleTime: Infinity,
      gcTime: Infinity,
    }),
};
