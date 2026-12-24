/** Server addresses of the gateway's login flow; visiting one leaves the application. */
export const AUTH_PATHS = {
  signUp: '/auth/register',
  signIn: '/auth/login',
  logOut: '/auth/logout',
} as const;
