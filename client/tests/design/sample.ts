import type { Channel } from '@/entities/channel';
import type { Profile, SavedTrack } from '@/entities/user';

// The data the baseline of the original was rendered with. Cover and avatar addresses are
// answered by the comparison spec.
const COVERS = ['/sample/cover-1.jpg', '/sample/cover-2.jpg', '/sample/cover-3.jpg'];

const CURRENT = {
  playId: 'sample',
  artist: 'DJ Healer',
  title: 'Great Escape',
  year: '2018',
  album: 'Nothing 2 Loose',
  label: 'All Possible Worlds',
};

export const CHANNELS: readonly Channel[] = [
  {
    id: 1,
    slug: 'traumprinz',
    streamUrl: '/stream/traumprinz',
    color: 'blue',
    tags: [
      'traumprinz',
      'lost house',
      'planet uterus',
      'dj metatron',
      'dj healer',
      'endless chill',
      'working environment',
      'prime minister of doom',
    ],
    current: CURRENT,
    covers: COVERS,
  },
  {
    id: 2,
    slug: 'yurets',
    streamUrl: '/stream/yurets',
    color: 'red',
    tags: [
      'yurets collection',
      'random selection',
      'best of',
      'literally anything',
      'musical encyclopedia',
      'nobrow mashup',
      'deep (re)search',
      'egalitarism',
    ],
    current: CURRENT,
    covers: COVERS,
  },
];

/** The original title screen listed three channels; a third keeps its block the same height. */
export const TITLE_CHANNELS = [...CHANNELS, { id: 3 }];

const TRACKS: readonly Omit<SavedTrack, 'id' | 'label' | 'channelId' | 'savedAt'>[] = [
  { title: 'Lost House Anthem', artist: 'DJ Metatron', album: '2 the Sky', year: '2015' },
  { title: 'Gone', artist: 'Traumprinz', album: 'Mothercave', year: '2014' },
  {
    title: 'Deep Space Nine Hundred and Ninety Nine',
    artist: 'Prince of Denmark',
    album: 'The Body Of The Night Sessions',
    year: '2013',
  },
  { title: 'Heaven', artist: 'DJ Healer', album: 'Nothing 2 Loose', year: '2018' },
  { title: 'Untitled', artist: 'Planet Uterus', album: 'Self Titled', year: '2012' },
];

export const PROFILE: Profile = {
  username: 'listener',
  bio: 'digging in the crates since 2011. strictly after midnight.',
  avatars: ['/sample/avatar-1.jpg', '/sample/avatar-2.jpg', '/sample/avatar-3.jpg'],
  tracks: Array.from({ length: 14 }, (_, index) => ({
    ...(TRACKS[index % TRACKS.length] as SavedTrack),
    id: `t${String(index)}`,
    label: '',
    channelId: 1,
    savedAt: '2026-01-01T00:00:00Z',
  })),
};
