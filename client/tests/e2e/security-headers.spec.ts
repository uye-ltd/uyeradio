import { readSecurityHeaders } from '../../scripts/security-headers.ts';

import { expect, test } from './fixtures';

// Runs against `vite preview` and, with E2E_BASE_URL, against the nginx image.
for (const path of ['/', '/missing', '/config.js', '/favicon-32.png']) {
  test(`sends the security headers on ${path}`, async ({ request }) => {
    const headers = (await request.get(path)).headers();

    for (const [name, value] of Object.entries(readSecurityHeaders())) {
      expect(headers[name.toLowerCase()], name).toBe(value);
    }
  });
}
