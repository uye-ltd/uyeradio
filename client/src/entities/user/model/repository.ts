import type { Me, Profile, ProfileChange } from './user';

/**
 * Port for listeners. `me` never fails for a visitor or a refused name; other calls throw the
 * errors of `errors.ts`.
 */
export interface UserRepository {
  me(): Promise<Me>;
  profile(username: string): Promise<Profile>;
  change(change: ProfileChange): Promise<Profile>;
  /** Saves the track of a play; repeating it changes nothing. */
  saveTrack(playId: string): Promise<void>;
  logOut(): Promise<void>;
}
