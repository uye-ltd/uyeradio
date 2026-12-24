import { isApiError, meChangeProfile, meProfile, meSaveTrack, usersUser } from '@/shared/api';
import type { ApiClient, ProfileOut } from '@/shared/api';
import { AUTH_PATHS } from '@/shared/config';

import {
  NameRefusedError,
  PlayGoneError,
  ProfileRejectedError,
  SignedOutError,
  UserNotFoundError,
} from '../model/errors';
import type { UserRepository } from '../model/repository';
import type { NameRefusal, Profile, ProfileChange } from '../model/user';

function toProfile({ username, bio, avatars, tracks }: ProfileOut): Profile {
  return {
    username,
    bio,
    avatars,
    tracks: tracks.map(({ channel_id, saved_at, ...track }) => ({
      ...track,
      channelId: channel_id,
      savedAt: saved_at,
    })),
  };
}

function nameRefusal(error: unknown): NameRefusal | null {
  const code = isApiError(error) ? error.problem?.code : undefined;
  return code === 'username_required' || code === 'username_taken' ? code : null;
}

/** Turns the failures every private request shares into domain errors. */
function toDomainError(error: unknown): unknown {
  if (isApiError(error, 401)) {
    return new SignedOutError();
  }
  return nameRefusal(error) === null ? error : new NameRefusedError();
}

const TOO_LARGE = 'The file is larger than 4 MiB.';

/** The changed fields only: undefined ones are left out of the form. */
function toBody({ bio, avatarNumber, avatarFile, deleteTrackIds }: ProfileChange) {
  return {
    ...(bio === undefined ? {} : { bio }),
    ...(avatarNumber === undefined ? {} : { avatar_number: avatarNumber }),
    ...(avatarFile === undefined ? {} : { avatar_file: avatarFile }),
    ...(deleteTrackIds === undefined ? {} : { delete_track_ids: [...deleteTrackIds] }),
  };
}

function toChangeError(error: unknown): unknown {
  // A proxy's 413 has no problem details.
  if (isApiError(error, 413)) {
    return new ProfileRejectedError(TOO_LARGE);
  }
  if (isApiError(error, 422)) {
    const detail = error.problem?.detail;
    return new ProfileRejectedError(typeof detail === 'string' ? detail : error.message);
  }
  return toDomainError(error);
}

/** User repository backed by `/api/v1`; the session is a cookie of the gateway. */
export function createHttpUserRepository(client: ApiClient): UserRepository {
  return {
    me: async () => {
      try {
        const { data } = await meProfile({ client, throwOnError: true });
        return { status: 'listener', profile: toProfile(data) };
      } catch (error) {
        if (isApiError(error, 401)) {
          return { status: 'anonymous' };
        }
        const reason = nameRefusal(error);
        if (reason !== null) {
          return { status: 'refused', reason };
        }
        throw error;
      }
    },
    profile: async (username) => {
      try {
        const { data } = await usersUser({ client, path: { username }, throwOnError: true });
        return toProfile(data);
      } catch (error) {
        throw isApiError(error, 404) ? new UserNotFoundError() : toDomainError(error);
      }
    },
    change: async (change) => {
      try {
        const { data } = await meChangeProfile({
          client,
          body: toBody(change),
          // The generated schema expects a string where the form carries a file.
          requestValidator: () => Promise.resolve(),
          throwOnError: true,
        });
        return toProfile(data);
      } catch (error) {
        throw toChangeError(error);
      }
    },
    saveTrack: async (playId) => {
      try {
        await meSaveTrack({ client, body: { play_id: playId }, throwOnError: true });
      } catch (error) {
        throw isApiError(error, 404) ? new PlayGoneError() : toDomainError(error);
      }
    },
    logOut: async () => {
      // The gateway's address, outside the API schema.
      await client.post({ url: AUTH_PATHS.logOut, throwOnError: true });
    },
  };
}
