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
    await expect(page.getByRole('heading', { name: '404 NOT FOUND' })).toBeVisible();
    await expect(page).toHaveTitle(`Page not found · ${APP_NAME}`);
  }

  await page.getByRole('link', { name: 'somewhere else' }).click();

  await expect(page).toHaveURL('/home');
});

test('moves from the title screen to the framed pages', async ({ page }) => {
  await page.goto('/');

  await page.getByRole('link', { name: APP_NAME }).click();

  await expect(page).toHaveURL('/home');
  await expect(page.getByRole('contentinfo')).toBeVisible();
});

test('serves the shells of the channel and profile pages', async ({ page }) => {
  await page.goto('/channel/1');
  await expect(page.getByRole('button', { name: 'play' })).toBeVisible();
  await expect(page.getByRole('slider', { name: 'volume' })).toBeVisible();

  await page.goto('/user/listener');
  await expect(page.getByRole('heading', { name: '@listener' })).toBeVisible();
});
