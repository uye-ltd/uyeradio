import { APP_NAME } from '../../src/shared/config/app-name.ts';

import { expect, test } from './fixtures';

test('shows the home page', async ({ page }) => {
  await page.goto('/');

  await expect(page.getByRole('heading', { name: APP_NAME })).toBeVisible();
  await expect(page).toHaveTitle(APP_NAME);
});

test('serves deep links and shows not found for unknown URLs', async ({ page }) => {
  // Dots in a segment do not make a route a static file.
  for (const path of ['/does-not-exist', '/reports/v1.2', '/users/alice@example.com']) {
    await page.goto(path);
    await expect(page.getByRole('heading', { name: 'Page not found' })).toBeVisible();
    await expect(page).toHaveTitle(`Page not found · ${APP_NAME}`);
  }

  await page.getByRole('link', { name: 'Go home' }).click();

  await expect(page).toHaveURL('/');
});
