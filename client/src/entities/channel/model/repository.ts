import type { Channel } from './channel';

/** Port for the station's channels. */
export interface ChannelRepository {
  list(): Promise<readonly Channel[]>;
  /**
   * Calls `onList` with the ids of all channels in order on every connection, and `onChange` with a
   * channel's state after that and on every track change, reconnecting by itself, until the
   * returned function is called.
   */
  watch(onList: (ids: readonly number[]) => void, onChange: (channel: Channel) => void): () => void;
}
