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

test('raises no CSP violation, not even a caught one', async ({ page }) => {
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (event) => {
      throw new Error(`CSP violation: ${event.violatedDirective} ${event.blockedURI}`);
    });
  });

  await page.goto('/home');

  await expect(page.getByRole('contentinfo')).toBeVisible();
});
