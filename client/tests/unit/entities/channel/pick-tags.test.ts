import { describe, expect, it } from 'vitest';

import { pickTags } from '@/entities/channel/model/pick-tags';

describe('pickTags', () => {
  it('picks the asked number of tags without repeats', () => {
    const line = pickTags(['a', 'b', 'c', 'd'], 3, () => 0.99);

    expect(line).toBe('d, c, b');
  });

  it('takes every tag when there are fewer than asked', () => {
    expect(pickTags(['a', 'b'], 6, () => 0)).toBe('a, b');
    expect(pickTags([], 6)).toBe('');
  });

  it('drops tags until the line fits the header', () => {
    const long = ['x'.repeat(100), 'y'.repeat(30), 'z'.repeat(30)];

    expect(pickTags(long, 3, () => 0)).toBe(`${long[0]!}, ${long[1]!}`);
  });

  it('keeps one tag that is longer than the limit', () => {
    expect(pickTags(['x'.repeat(200)], 8)).toHaveLength(200);
  });
});
