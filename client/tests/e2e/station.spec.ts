import type { Page } from '@playwright/test';

import { expect, test } from './fixtures';

/** The sources of the audio element's connections, as the page asks to play them. */
async function recordAudio(page: Page): Promise<() => Promise<string[]>> {
  await page.addInitScript(() => {
    const log: string[] = [];
    Object.assign(window, { audioLog: log });
    const original = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'play');
    const play = original?.value as () => Promise<void>;
    HTMLMediaElement.prototype.play = function record(this: HTMLMediaElement) {
      log.push(new URL(this.src).pathname);
      this.addEventListener('emptied', () => log.push('emptied'), { once: true });
      this.addEventListener('playing', () => log.push('playing'), { once: true });
      return play.call(this);
    };
  });
  return () => page.evaluate(() => (window as unknown as { audioLog: string[] }).audioLog);
}

const nextTrack = (page: Page, channel: number): Promise<unknown> =>
  page.evaluate((id) => fetch(`/__mock__/tracks/${String(id)}`, { method: 'POST' }), channel);

/** Signs in to the mocks; the gateway's own pages are not part of the application. */
const signIn = async (page: Page, next: string): Promise<void> => {
  await page.goto('/home');
  await page.evaluate(() => {
    sessionStorage.setItem('uyeradio:mock-session', '1');
  });
  await page.goto(next);
};

test('plays on request and keeps playing across pages', async ({ page }) => {
  const audio = await recordAudio(page);
  await page.goto('/channel/1');
  await expect(page.locator('[data-part="song"]')).toContainText('Great Escape');
  expect(await audio()).toEqual([]);

  await page.getByRole('button', { name: 'play' }).click();
  await expect.poll(audio).toEqual(['/stream/traumprinz', 'playing']);

  await page.getByRole('link', { name: /CHANNEL 2/ }).click();
  await expect(page.getByRole('button', { name: 'play' })).toBeVisible();
  await page.getByRole('link', { name: /CHANNEL 1/ }).click();
  await expect(page.getByRole('button', { name: 'stop' })).toBeVisible();
  expect(await audio()).toEqual(['/stream/traumprinz', 'playing']);

  await page.getByRole('button', { name: 'stop' }).click();
  await expect.poll(audio).toEqual(['/stream/traumprinz', 'playing', 'emptied']);
});

test('changes the track and the covers live', async ({ page }) => {
  await page.goto('/channel/1');
  const cover = page.getByRole('img', { name: 'Cover of the track on air' });
  await expect(page.locator('[data-part="song"]')).toContainText('Great Escape');
  const before = await cover.getAttribute('src');

  await nextTrack(page, 1);

  await expect(page.locator('[data-part="song"]')).toContainText('Gone');
  await expect(cover).not.toHaveAttribute('src', before ?? '');
  await expect(page.locator('[data-part="mid-cover"]')).toHaveAttribute('src', before ?? '');
});

test('links to the gateway with a way back', async ({ page }) => {
  await page.goto('/channel/2');

  await expect(page.getByRole('link', { name: 'sign_in' })).toHaveAttribute(
    'href',
    '/auth/login?next=%2Fchannel%2F2',
  );
  await expect(page.getByRole('link', { name: 'sign_up' })).toHaveAttribute(
    'href',
    '/auth/register?next=%2Fchannel%2F2',
  );
});

test('saves a track, edits the profile, and logs out', async ({ page }) => {
  await signIn(page, '/channel/1');
  const save = page.getByRole('button', { name: 'save' });
  await save.click();
  await expect(save).toBeDisabled();

  await page.getByRole('link', { name: 'profile' }).click();
  await expect(page.getByRole('listitem')).toContainText('Great Escape - DJ Healer');
  await page.getByRole('link', { name: '__edit' }).click();
  await page.getByRole('textbox').fill('after midnight');
  await page.locator('[data-part="track-1"]').click();
  await expect(page.getByRole('checkbox', { name: /Great Escape/ })).toBeChecked();
  await page.getByRole('button', { name: 'apply' }).click();
  await expect(page.getByRole('checkbox')).toHaveCount(0);
  await page.getByRole('link', { name: 'cancel' }).click();
  await expect(page.locator('[data-part="bio"]')).toHaveText('after midnight');

  await page.getByRole('button', { name: 'log_out' }).click();
  await expect(page.getByRole('heading', { name: 'Listeners only' })).toBeVisible();
});

test('explains a failed login without starting another', async ({ page }) => {
  await page.goto('/?login_error=expired');

  await expect(page.getByRole('alert')).toContainText('took too long');
  await expect(page).toHaveURL('/');
});

test('shows not found for a missing channel', async ({ page }) => {
  await page.goto('/channel/9');

  await expect(page.getByRole('heading', { name: '404 NOT FOUND' })).toBeVisible();
  await expect(page.getByRole('contentinfo')).toHaveCount(0);
});
