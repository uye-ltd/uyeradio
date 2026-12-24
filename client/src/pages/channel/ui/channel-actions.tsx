import type { ReactNode } from 'react';

import { SessionLinks } from '@/entities/user';
import type { Session } from '@/entities/user';
import { Button, ButtonRow, VolumeSlider } from '@/shared/ui';

export interface PlayerControls {
  readonly playing: boolean;
  /** From 0 to 1. */
  readonly volume: number;
  readonly onToggle?: (() => void) | undefined;
  readonly onVolumeChange?: ((volume: number) => void) | undefined;
}

export interface SaveControls {
  /** True once the track on air is saved. */
  readonly disabled: boolean;
  readonly onSave?: (() => void) | undefined;
}

export interface ChannelActionsProps {
  /** Undefined while unknown. */
  readonly session: Session | null | undefined;
  readonly player: PlayerControls;
  readonly save: SaveControls;
}

/** `play`, `save` for a listener, the account links, and the volume. */
export function ChannelActions({ session, player, save }: ChannelActionsProps): ReactNode {
  return (
    <ButtonRow end={<VolumeSlider value={player.volume} onChange={player.onVolumeChange} />}>
      <Button part="button-play" onClick={player.onToggle}>
        {player.playing ? 'stop' : 'play'}
      </Button>
      {typeof session?.username === 'string' && (
        <Button part="button-save" onClick={save.onSave} disabled={save.disabled}>
          save
        </Button>
      )}
      <SessionLinks session={session} />
    </ButtonRow>
  );
}
