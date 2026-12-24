import { defineConfig, devices } from '@playwright/test';

const PORT = 4173;
const isCI = Boolean(process.env['CI']);
// Set to test a running deployment instead of `vite preview`.
const externalBaseUrl = process.env['E2E_BASE_URL'];

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 2 : 0,
  reporter: isCI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: externalBaseUrl ?? `http://localhost:${String(PORT)}`,
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  // The production bundle served by `vite preview`, with the API mocked by MSW.
  webServer: externalBaseUrl
    ? undefined
    : {
        command: 'pnpm exec vite build && pnpm exec vite preview',
        url: `http://localhost:${String(PORT)}`,
        reuseExistingServer: !isCI,
        env: { APP_ENABLE_MOCKS: 'true' },
        timeout: 120_000,
      },
});
