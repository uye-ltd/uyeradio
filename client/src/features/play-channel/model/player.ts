import { backoffDelay } from '@/shared/lib/backoff';
import { readStored, writeStored } from '@/shared/lib/storage';

/** The part of `HTMLAudioElement` that the player uses. */
export type AudioLike = Pick<
  HTMLAudioElement,
  | 'addEventListener'
  | 'ended'
  | 'load'
  | 'pause'
  | 'play'
  | 'preload'
  | 'removeAttribute'
  | 'src'
  | 'volume'
>;

export interface Station {
  readonly id: number;
  readonly streamUrl: string;
}

export interface PlayerState {
  /** The channel chosen last; null before the first play. */
  readonly channelId: number | null;
  /** `connecting` also covers waiting to reconnect. */
  readonly status: 'stopped' | 'connecting' | 'playing';
  /** From 0 to 1. */
  readonly volume: number;
}

/** Plays one live stream at a time. */
export interface Player {
  readonly subscribe: (listener: () => void) => () => void;
  readonly getState: () => PlayerState;
  /** Connects to the station, leaving any other; without one, to the station chosen last. */
  readonly play: (station?: Station) => void;
  /** Drops the connection and stops retrying. */
  readonly stop: () => void;
  readonly setVolume: (volume: number) => void;
}

const VOLUME_KEY = 'uyeradio:volume';
/** Silence longer than this means the connection is dead. */
const STALL_MS = 10_000;

const clampVolume = (volume: number): number => Math.min(1, Math.max(0, volume));

function storedVolume(): number {
  const volume = Number.parseFloat(readStored(VOLUME_KEY) ?? '');
  return Number.isFinite(volume) ? clampVolume(volume) : 1;
}

/** Creates the player around one audio element, which keeps the permission to play it got. */
export function createPlayer(createAudio: () => AudioLike = () => new Audio()): Player {
  const listeners = new Set<() => void>();
  let state: PlayerState = { channelId: null, status: 'stopped', volume: storedVolume() };
  let audio: AudioLike | undefined;
  let station: Station | undefined;
  let connection: AbortController | undefined;
  let watchdog: ReturnType<typeof setTimeout> | undefined;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let attempt = 0;

  const update = (change: Partial<PlayerState>): void => {
    state = { ...state, ...change };
    for (const listener of listeners) {
      listener();
    }
  };

  // Removing the source closes the request, so no buffered audio is left for the next play.
  const disconnect = (): void => {
    clearTimeout(watchdog);
    clearTimeout(retryTimer);
    if (connection === undefined || audio === undefined) {
      return;
    }
    connection.abort();
    connection = undefined;
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
  };

  const stop = (): void => {
    disconnect();
    update({ status: 'stopped' });
  };

  const retry = (): void => {
    disconnect();
    update({ status: 'connecting' });
    retryTimer = setTimeout(connect, backoffDelay(attempt++));
  };

  const watch = (): void => {
    clearTimeout(watchdog);
    watchdog = setTimeout(retry, STALL_MS);
  };

  function connect(): void {
    if (station === undefined) {
      return;
    }
    disconnect();
    const element = (audio ??= createAudio());
    connection = new AbortController();
    const { signal } = connection;
    const on = (type: string, listener: () => void): void => {
      element.addEventListener(type, listener, { signal });
    };
    on('playing', () => {
      attempt = 0;
      watch();
      update({ status: 'playing' });
    });
    on('timeupdate', watch);
    on('error', retry);
    on('ended', retry);
    // Someone else paused it: a media key, unplugged headphones, another application.
    on('pause', () => {
      if (!element.ended) {
        stop();
      }
    });

    element.preload = 'none';
    element.volume = state.volume;
    element.src = station.streamUrl;
    watch();
    update({ status: 'connecting' });
    element.play().catch((error: unknown) => {
      if (signal.aborted) {
        return;
      }
      // The browser wants a press of `play` first.
      if (error instanceof DOMException && error.name === 'NotAllowedError') {
        stop();
      } else {
        retry();
      }
    });
  }

  return {
    subscribe: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    getState: () => state,
    play: (next) => {
      station = next ?? station;
      if (station === undefined) {
        return;
      }
      attempt = 0;
      update({ channelId: station.id });
      connect();
    },
    stop,
    setVolume: (volume) => {
      const next = clampVolume(volume);
      writeStored(VOLUME_KEY, String(next));
      if (audio !== undefined) {
        audio.volume = next;
      }
      update({ volume: next });
    },
  };
}
