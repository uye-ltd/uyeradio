/** Server addresses of the gateway's login flow. */
export const AUTH_PATHS = {
  signUp: '/auth/register',
  signIn: '/auth/login',
  logOut: '/auth/logout',
} as const;

/** Address that signs in or up and comes back to the path `next`. */
export function authUrl(address: string, next: string): string {
  return `${address}?next=${encodeURIComponent(next)}`;
}
