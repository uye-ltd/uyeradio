import AxeBuilder from '@axe-core/playwright';

import { expect, test } from './fixtures';

for (const path of ['/', '/home', '/channel/1', '/user/listener', '/missing']) {
  test(`has no detectable accessibility violations on ${path}`, async ({ page }) => {
    await page.goto(path);
    await expect(page.getByRole('heading', { level: 1 })).toBeAttached();

    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag22aa'])
      .analyze();

    expect(results.violations).toEqual([]);
  });
}
