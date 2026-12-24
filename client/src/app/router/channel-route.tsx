import { useParams } from '@tanstack/react-router';
import type { ReactNode } from 'react';

import { useChannels } from '@/entities/channel';
import type { Channel } from '@/entities/channel';
import { useSession } from '@/entities/user';
import { usePlayer } from '@/features/play-channel';
import { useSaveTrack } from '@/features/save-track';
import { ChannelPage } from '@/pages/channel';
import { Notice, NoticeArea } from '@/shared/ui';

import { Missing } from './missing';

function ChannelOnAir({
  channelId,
  channel,
}: {
  readonly channelId: number;
  readonly channel: Channel | null;
}): ReactNode {
  const session = useSession();
  const { player, state } = usePlayer();
  const save = useSaveTrack({
    username: session?.username,
    channelId,
    playId: channel?.current?.playId,
  });
  const playing = state.channelId === channelId && state.status !== 'stopped';

  return (
    <>
      <ChannelPage
        channelId={channelId}
        channel={channel}
        session={session}
        player={{
          playing,
          volume: state.volume,
          onToggle: () => {
            if (playing) {
              player.stop();
            } else if (channel !== null) {
              player.play(channel);
            }
          },
          onVolumeChange: player.setVolume,
        }}
        save={{ disabled: save.disabled, onSave: save.save }}
      />
      {save.error !== undefined && (
        <NoticeArea>
          <Notice message={save.error} />
        </NoticeArea>
      )}
    </>
  );
}

export function ChannelRoute(): ReactNode {
  const { channelId } = useParams({ from: '/frame/channel/$channelId' });
  const { data: channels } = useChannels();
  const id = /^[1-9]\d*$/.test(channelId) ? Number(channelId) : null;
  const channel = channels?.find((candidate) => candidate.id === id);
  if (id === null || (channels !== undefined && channel === undefined)) {
    return <Missing />;
  }
  return <ChannelOnAir channelId={id} channel={channel ?? null} />;
}
