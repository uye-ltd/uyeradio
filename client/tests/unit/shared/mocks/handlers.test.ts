import { describe, expect, it } from 'vitest';

import { createHandlers } from '@/shared/mocks/handlers';
import { server } from '@tests/support';

describe('mock handlers', () => {
  it.each(['/live', '/ready'])('answers %s as healthy', async (path) => {
    server.use(...createHandlers());

    const response = await fetch(path);

    await expect(response.json()).resolves.toMatchObject({ status: 'ok' });
  });
});
