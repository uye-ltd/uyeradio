import { describe, expect, it } from 'vitest';

import { readProfileChange } from '@/features/edit-profile/model/profile-change';

function form(entries: readonly (readonly [string, string | Blob])[]): FormData {
  const data = new FormData();
  for (const [name, value] of entries) {
    data.append(name, value);
  }
  return data;
}

describe('readProfileChange', () => {
  it('leaves untouched fields out', () => {
    const untouched = form([
      ['bio', 'a\r\nb'],
      ['avatar_number', '0'],
      ['avatar_file', new File([], '')],
    ]);

    expect(readProfileChange(untouched, 'a\nb')).toBeNull();
  });

  it('reads what changed', () => {
    const file = new File(['x'], 'a.png');
    const changed = form([
      ['bio', ''],
      ['avatar_number', '007'],
      ['avatar_file', file],
      ['delete_track_ids', 't1'],
    ]);

    const change = readProfileChange(changed, 'old');

    expect(change).toMatchObject({ bio: '', avatarNumber: 7, deleteTrackIds: ['t1'] });
    expect(change?.avatarFile?.name).toBe('a.png');
  });
});
