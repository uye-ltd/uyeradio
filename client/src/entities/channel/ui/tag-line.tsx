import { useState } from 'react';
import type { ReactNode } from 'react';

import { pickTags } from '../model/pick-tags';

export interface TagLineProps {
  readonly tags: readonly string[];
  readonly count: number;
  readonly random?: (() => number) | undefined;
}

/** A random selection of a channel's tags, kept while the component stays mounted. */
export function TagLine({ tags, count, random }: TagLineProps): ReactNode {
  const [line] = useState(() => pickTags(tags, count, random));
  return line;
}
