/** The signed-in listener. */
export interface Session {
  readonly username: string;
}

export interface SavedTrack {
  readonly id: string;
  readonly title: string;
  readonly artist: string;
  readonly album: string;
  readonly year: string;
}

export interface Profile {
  readonly username: string;
  readonly bio: string;
  /** Avatar addresses, newest first, up to three. */
  readonly avatars: readonly string[];
  /** Newest first. */
  readonly tracks: readonly SavedTrack[];
}
