import { useSyncExternalStore } from 'react';

import { createRequiredContext } from '@/shared/lib/react';

import type { Player, PlayerState } from './player';

const { Provider, useValue } = createRequiredContext<Player>('PlayerContext');

/** Provides the player, which outlives the pages. */
export const PlayerProvider = Provider;

/** Returns the player and its current state. */
export function usePlayer(): { readonly player: Player; readonly state: PlayerState } {
  const player = useValue();
  return { player, state: useSyncExternalStore(player.subscribe, player.getState) };
}
