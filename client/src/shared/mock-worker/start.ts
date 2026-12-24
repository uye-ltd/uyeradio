import { setupWorker } from 'msw/browser';

import { createHandlers, createMockBackend } from '@/shared/mocks';

const SESSION_KEY = 'uyeradio:mock-session';

/** Where a login returns to: a path of this site, as the gateway requires. */
function nextPath(search: string): string {
  const next = new URLSearchParams(search).get('next');
  return next !== null && /^\/(?![/\\])/.test(next) ? next : '/';
}

/** Starts the mock service worker; requests without a handler go to the network. */
export async function startMockWorker(baseUrl: string): Promise<void> {
  const backend = createMockBackend({
    signedIn: window.sessionStorage.getItem(SESSION_KEY) !== null,
    onSignedIn: (signedIn) => {
      if (signedIn) {
        window.sessionStorage.setItem(SESSION_KEY, '1');
      } else {
        window.sessionStorage.removeItem(SESSION_KEY);
      }
    },
  });
  const { pathname, search } = window.location;
  // The worker cannot answer a navigation, so the application plays the gateway's login itself.
  if (pathname === '/auth/login' || pathname === '/auth/register') {
    backend.signIn(true);
    window.location.replace(nextPath(search));
    await new Promise<never>(() => undefined);
  }
  const worker = setupWorker(...createHandlers(baseUrl, backend));
  await worker.start({ onUnhandledFrame: 'bypass', quiet: true });
}
