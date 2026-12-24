export type { EventSourceFactory, EventSourceLike } from './api/event-feed';
export { createHttpChannelRepository } from './api/http-channel-repository';
export type { Channel, NowPlaying } from './model/channel';
export { channelQueries } from './model/queries';
export type { ChannelRepository } from './model/repository';
export { ChannelRepositoryProvider } from './model/repository-context';
export { useChannelFeed, useChannels } from './model/use-channels';
export { TagLine } from './ui/tag-line';
