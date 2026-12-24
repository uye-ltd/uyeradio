import type { Channel } from './channel';

/** Port for the station's channels. */
export interface ChannelRepository {
  list(): Promise<readonly Channel[]>;
  /**
   * Calls `onChange` with a channel's state on every connection and track change, reconnecting by
   * itself, until the returned function is called.
   */
  watch(onChange: (channel: Channel) => void): () => void;
}
