/** A signed-in listener; the name is null when the server refuses the login's name. */
export interface Session {
  readonly username: string | null;
}

export interface SavedTrack {
  readonly id: string;
  readonly title: string;
  readonly artist: string;
  readonly album: string;
  readonly year: string;
  readonly label: string;
  readonly channelId: number;
  readonly savedAt: string;
}

export interface Profile {
  readonly username: string;
  readonly bio: string;
  /** Avatar addresses, newest first, up to three. */
  readonly avatars: readonly string[];
  /** Newest first. */
  readonly tracks: readonly SavedTrack[];
}

/** Why the server refuses the name of a login. */
export type NameRefusal = 'username_required' | 'username_taken';

/** Who the visitor is. */
export type Me =
  | { readonly status: 'anonymous' }
  | { readonly status: 'refused'; readonly reason: NameRefusal }
  | { readonly status: 'listener'; readonly profile: Profile };

/** The fields of the profile form that the listener changed. */
export interface ProfileChange {
  readonly bio?: string;
  readonly avatarNumber?: number;
  readonly avatarFile?: File;
  readonly deleteTrackIds?: readonly string[];
}
