import type { ProfileChange } from '@/entities/user';

function bioChange(form: FormData, currentBio: string): ProfileChange {
  const value = form.get('bio');
  const bio = typeof value === 'string' ? value.replaceAll('\r\n', '\n') : currentBio;
  return bio === currentBio ? {} : { bio };
}

function avatarChange(form: FormData): ProfileChange {
  const number = Number(form.get('avatar_number'));
  const file = form.get('avatar_file');
  return {
    // `0` and an empty box mean no library picture.
    ...(Number.isInteger(number) && number > 0 ? { avatarNumber: number } : {}),
    // A file input left empty still sends a nameless empty file.
    ...(file instanceof File && file.size > 0 ? { avatarFile: file } : {}),
  };
}

/** Reads the changed fields of the profile form; null when nothing changed. */
export function readProfileChange(form: FormData, currentBio: string): ProfileChange | null {
  const deleteTrackIds = form.getAll('delete_track_ids').map(String);
  const change: ProfileChange = {
    ...bioChange(form, currentBio),
    ...avatarChange(form),
    ...(deleteTrackIds.length > 0 ? { deleteTrackIds } : {}),
  };
  return Object.keys(change).length > 0 ? change : null;
}
