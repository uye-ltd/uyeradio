import '@testing-library/jest-dom/vitest';

import { cleanup } from '@testing-library/react';
import { afterAll, afterEach, beforeAll, beforeEach, vi } from 'vitest';

import { server } from './msw';

beforeAll(() => {
  // Any request without a handler fails the test; tests never reach the network.
  server.listen({ onUnhandledFrame: 'error' });
});

beforeEach(() => {
  // Script tests run without a DOM.
  if (typeof window !== 'undefined') {
    window.localStorage.clear();
    window.sessionStorage.clear();
  }

  // Unexpected warnings and errors fail the test, like `filterwarnings = error` in pytest.
  for (const method of ['warn', 'error'] as const) {
    vi.spyOn(console, method).mockImplementation((...args: unknown[]) => {
      throw new Error(`Unexpected console.${method}: ${args.map(String).join(' ')}`);
    });
  }
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
});

afterAll(() => {
  server.close();
});
