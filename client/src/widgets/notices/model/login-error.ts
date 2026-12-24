const MESSAGES: ReadonlyMap<string, string> = new Map([
  ['denied', 'The login was cancelled.'],
  ['expired', 'The login took too long. Try again.'],
  ['failed', 'The login did not succeed. Try again.'],
  ['unavailable', 'Login is unavailable right now. Try again later.'],
]);

/** Words for a `login_error` of the gateway; an unknown reason reads as a failure. */
export function loginErrorMessage(reason: string): string {
  return MESSAGES.get(reason) ?? 'The login did not succeed. Try again.';
}
