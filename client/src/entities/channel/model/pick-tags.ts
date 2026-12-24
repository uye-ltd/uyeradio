const MAX_LINE_LENGTH = 140;

/** Random `count` tags, fewer when their comma-separated line would not fit the header. */
export function pickTags(
  tags: readonly string[],
  count: number,
  random: () => number = Math.random,
): string {
  const pool = [...tags];
  const picked: string[] = [];
  while (picked.length < count && pool.length > 0) {
    picked.push(...pool.splice(Math.floor(random() * pool.length), 1));
  }
  while (picked.length > 1 && picked.join(', ').length > MAX_LINE_LENGTH) {
    picked.pop();
  }
  return picked.join(', ');
}
