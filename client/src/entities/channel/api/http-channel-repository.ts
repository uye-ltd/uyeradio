import { apiSchemas, publicChannels } from '@/shared/api';
import type { ApiClient, ChannelOut } from '@/shared/api';
import type { Logger } from '@/shared/lib/logger';

import type { Channel } from '../model/channel';
import type { ChannelRepository } from '../model/repository';

import { watchEvents } from './event-feed';
import type { EventSourceFactory } from './event-feed';

function toChannel({ stream_url, current, ...channel }: ChannelOut): Channel {
  return {
    ...channel,
    streamUrl: stream_url,
    current:
      current === null
        ? null
        : {
            playId: current.play_id,
            title: current.title,
            artist: current.artist,
            album: current.album,
            year: current.year,
            label: current.label,
          },
  };
}

/** Channel repository backed by `/api/v1/public`; changes arrive as server-sent events. */
export function createHttpChannelRepository(
  client: ApiClient,
  logger: Logger,
  createEventSource: EventSourceFactory = (url) => new EventSource(url),
): ChannelRepository {
  return {
    list: async () => {
      const { data } = await publicChannels({ client, throwOnError: true });
      return data.channels.map(toChannel);
    },
    watch: (onChange) =>
      watchEvents(
        createEventSource,
        `${client.getConfig().baseUrl ?? ''}/api/v1/public/events`,
        'channel',
        (data) => {
          try {
            onChange(toChannel(apiSchemas.zChannelOut.parse(JSON.parse(data))));
          } catch (error) {
            logger.warn('Ignored a malformed channel event', { error });
          }
        },
      ),
  };
}
