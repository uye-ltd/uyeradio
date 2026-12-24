const FIRST_DELAY_MS = 1000;
const MAX_DELAY_MS = 30_000;

/** Wait before reconnection attempt number `attempt`, counted from zero: doubles up to 30 s. */
export function backoffDelay(attempt: number): number {
  return Math.min(FIRST_DELAY_MS * 2 ** attempt, MAX_DELAY_MS);
}
