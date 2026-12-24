import { expect, test } from './fixtures';

test.describe('without runtime configuration', () => {
  test.use({ allowedBrowserErrors: [/config\.js did not load/] });

  test('shows why the app did not start', async ({ page }) => {
    await page.route('/config.js', (route) =>
      route.fulfill({ contentType: 'text/javascript', body: '' }),
    );

    await page.goto('/');

    await expect(page.getByText(/Runtime configuration is missing/)).toBeVisible();
  });
});
