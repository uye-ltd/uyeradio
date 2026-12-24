import { defineConfig, devices } from '@playwright/test';

const PORT = 4174;

export default defineConfig({
  testDir: './tests/design',
  fullyParallel: true,
  workers: 2,
  reporter: 'list',
  use: { baseURL: `http://127.0.0.1:${String(PORT)}` },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  // The dev server: the harness renders pages with sample data and is not part of the build.
  webServer: {
    command: `pnpm css:types && pnpm exec vite --port ${String(PORT)}`,
    url: `http://127.0.0.1:${String(PORT)}/tests/design/index.html`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
