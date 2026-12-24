import type { ChannelOut, CurrentTrack, ProfileOut, SavedTrackOut } from '@/shared/api';

const STARTED_AT = '2026-01-01T00:00:00Z';

const TRACKS = [
  { artist: 'DJ Healer', title: 'Great Escape', album: 'Nothing 2 Loose', year: '2018' },
  { artist: 'Traumprinz', title: 'Gone', album: 'Mothercave', year: '2014' },
  { artist: 'DJ Metatron', title: 'Lost House Anthem', album: '2 the Sky', year: '2015' },
] as const;

const LABEL = 'All Possible Worlds';

/** Name of the listener that signs in to the mocks. */
export const MOCK_USERNAME = 'listener';

const digest = (channel: number, play: number): string =>
  `${String(channel)}${String(play)}`.padStart(64, '0');

const uuid = (number: number): string =>
  `00000000-0000-4000-8000-${String(number).padStart(12, '0')}`;

function play(channel: number, number: number): CurrentTrack {
  const track = TRACKS[number % TRACKS.length] ?? TRACKS[0];
  return { ...track, label: LABEL, play_id: uuid(channel * 1000 + number), started_at: STARTED_AT };
}

export interface MockBackendOptions {
  readonly signedIn?: boolean;
  /** Told of a sign-in or sign-out, so a browser can keep it across page loads. */
  readonly onSignedIn?: (signedIn: boolean) => void;
}

/** The server's state behind the handlers. */
export function createMockBackend({ signedIn = false, onSignedIn }: MockBackendOptions = {}) {
  let session = signedIn;
  let refusal: 'username_required' | 'username_taken' | null = null;
  const plays = new Map([
    [1, 0],
    [2, 0],
  ]);
  const silent = new Set<number>();
  const listeners = new Set<(channel: ChannelOut) => void>();
  const tracks: SavedTrackOut[] = [];
  let bio = 'digging in the crates';
  let avatar = 1;

  const channel = (id: number, slug: string, color: 'blue' | 'red', tags: string[]): ChannelOut => {
    const number = plays.get(id) ?? 0;
    return {
      id,
      slug,
      color,
      tags,
      stream_url: `/stream/${slug}`,
      current: silent.has(id) ? null : play(id, number),
      covers: [number, number - 1, number - 2]
        .filter((n) => n >= 0)
        .map((n) => `/api/v1/public/covers/${digest(id, n)}.webp`),
    };
  };
  const channels = (): ChannelOut[] => [
    channel(1, 'traumprinz', 'blue', ['traumprinz', 'lost house', 'planet uterus', 'dj healer']),
    channel(2, 'yurets', 'red', ['yurets collection', 'random selection', 'best of']),
  ];

  const announce = (id: number): void => {
    const changed = channels().find((candidate) => candidate.id === id);
    if (changed) {
      for (const listener of listeners) {
        listener(changed);
      }
    }
  };

  return {
    channels,
    get signedIn() {
      return session;
    },
    get refusal() {
      return refusal;
    },
    signIn(value: boolean) {
      session = value;
      onSignedIn?.(value);
    },
    refuse(value: typeof refusal) {
      refusal = value;
    },
    listen(listener: (channel: ChannelOut) => void): () => void {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    /** Puts the next track on air and tells the listeners. */
    nextTrack(id: number) {
      plays.set(id, (plays.get(id) ?? 0) + 1);
      announce(id);
    },
    /** Takes the track off air, as when the reports stop, or brings it back. */
    silence(id: number, value: boolean) {
      if (value) {
        silent.add(id);
      } else {
        silent.delete(id);
      }
      announce(id);
    },
    profile(username: string): ProfileOut | null {
      const own = username.toLowerCase() === MOCK_USERNAME;
      if (!own && username !== 'other') {
        return null;
      }
      const base = `/api/v1/users/${username}/avatars`;
      return {
        username: own ? MOCK_USERNAME : username,
        bio: own ? bio : '',
        avatars: [
          `${base}/1?v=${String(avatar)}`,
          `${base}/2?v=${String(avatar)}`,
          `${base}/3?v=${String(avatar)}`,
        ],
        tracks: own ? [...tracks] : [],
      };
    },
    /** `201` when added, `200` when already there, `404` for an unknown play. */
    save(playId: string): 200 | 201 | 404 {
      if (tracks.some((track) => track.id === playId)) {
        return 200;
      }
      for (const state of channels()) {
        if (state.current?.play_id === playId) {
          const { title, artist, album, year, label } = state.current;
          tracks.unshift({
            id: playId,
            title,
            artist,
            album,
            year,
            label,
            channel_id: state.id,
            saved_at: STARTED_AT,
          });
          return 201;
        }
      }
      return 404;
    },
    change(change: { bio: string | null; newAvatar: boolean; deleteIds: readonly string[] }) {
      bio = change.bio ?? bio;
      avatar += change.newAvatar ? 1 : 0;
      for (const id of change.deleteIds) {
        const index = tracks.findIndex((track) => track.id === id);
        if (index >= 0) {
          tracks.splice(index, 1);
        }
      }
    },
  };
}

export type MockBackend = ReturnType<typeof createMockBackend>;
