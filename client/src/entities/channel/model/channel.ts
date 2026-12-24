/** Track on air, as reported by the server. */
export interface NowPlaying {
  readonly playId: string;
  readonly title: string;
  readonly artist: string;
  readonly album: string;
  readonly year: string;
  readonly label: string;
}

export interface Channel {
  /** Positive integer used in page addresses. */
  readonly id: number;
  /** Name of the channel's stream mount. */
  readonly slug: string;
  readonly color: 'red' | 'blue';
  readonly tags: readonly string[];
  /** Address of the audio stream. */
  readonly streamUrl: string;
  readonly current: NowPlaying | null;
  /** Cover addresses, newest first: the current track, then the two before it. */
  readonly covers: readonly string[];
}
