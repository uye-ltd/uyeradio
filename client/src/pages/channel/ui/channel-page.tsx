import type { ReactNode } from 'react';

import { TagLine } from '@/entities/channel';
import type { Channel } from '@/entities/channel';
import { BackCovers, Column, FrontCover, InfoBlock, Stage } from '@/shared/ui';

import { ChannelActions } from './channel-actions';
import type { ChannelActionsProps } from './channel-actions';
import { NowPlayingText } from './now-playing';

import styles from './channel-page.module.css';

export interface ChannelPageProps extends ChannelActionsProps {
  readonly channelId: number;
  /** Null until the channel list arrives. */
  readonly channel: Channel | null;
  readonly random?: (() => number) | undefined;
}

const EMPTY: Pick<Channel, 'color' | 'covers' | 'tags' | 'current'> = {
  color: 'red',
  covers: [],
  tags: [],
  current: null,
};

/** A channel on air: tags, covers of the last three tracks, controls, and the track's tags. */
export function ChannelPage({
  channelId,
  channel,
  random,
  ...actions
}: ChannelPageProps): ReactNode {
  const { color, covers, tags, current } = channel ?? EMPTY;
  const [cover, previous, earlier] = covers;
  return (
    <Stage>
      <BackCovers color={color} mid={previous} back={earlier} />
      <Column
        side="left"
        top={
          <InfoBlock>
            <div className={styles.tags}>
              <span className={styles.tagLine} data-part="channel-tags">
                <TagLine
                  key={`${String(channelId)}-${String(tags.length)}`}
                  tags={tags}
                  count={8}
                  random={random}
                />
              </span>
            </div>
            <div className={styles.numberBox}>
              <h1 className={styles.number} data-color={color} data-part="channel-number">
                <span className={styles.hidden}>Channel </span>
                {channelId}
              </h1>
            </div>
          </InfoBlock>
        }
        bottom={<FrontCover color={color} src={cover} alt="Cover of the track on air" />}
      />
      <Column
        side="right"
        actions={<ChannelActions {...actions} />}
        bottom={
          <div className={styles.songSlot}>
            <NowPlayingText track={current} />
          </div>
        }
      />
    </Stage>
  );
}
