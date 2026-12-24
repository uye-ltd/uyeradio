import { mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

interface Measured {
  readonly box: readonly number[];
  readonly fontSize: string;
  readonly color: string;
  readonly background: string;
}
type Scenes = Readonly<Record<string, Readonly<Record<string, Measured>>>>;

/** Boxes and colours of the original pages: viewport, then scene, then element. */
const BASELINE = JSON.parse(
  readFileSync(join(import.meta.dirname, 'baseline.json'), 'utf8'),
) as Readonly<Record<string, Scenes>>;

const TOLERANCE = 2;

/** Intended differences from the original, as `scene:element:property`. */
const DEVIATIONS: readonly { readonly match: RegExp; readonly reason: string }[] = [
  {
    match: /^channel1-\w+:channel-number:color$/,
    reason: 'Channel 1 is the blue channel: its number and mask are blue.',
  },
];

// Elements whose text colour and size are visible; the others only have a box.
const TEXT =
  /^(sidebar-|footer-text|button-|title|text|link-|lead-|logo-|channel-|song|username|bio|track-|number|file|apply|cancel)/;

// Optional folders: screenshots of every scene, and the images behind the sample addresses.
const SHOTS = process.env['DESIGN_SHOTS'];
const IMAGES = process.env['DESIGN_IMAGES'];
const PIXEL = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABXvMqLgAAAABJRU5ErkJggg==',
  'base64',
);

/** Interactions that lead from a scene to its `scene--state`. */
const STATES: Readonly<Record<string, (page: Page) => Promise<void>>> = {
  'channel1-user--hover': (page) => page.getByRole('button', { name: 'play' }).hover(),
  'channel1-user--pressed': async (page) => {
    await page.getByRole('button', { name: 'play' }).hover();
    await page.mouse.down();
  },
  'channel1-user--playing': async (page) => {
    await page.getByRole('button', { name: 'play' }).click();
    await page.mouse.move(0, 0);
  },
  // Saved while playing, as the baseline was taken.
  'channel1-user--saved': async (page) => {
    await page.getByRole('button', { name: 'play' }).click();
    await page.getByRole('button', { name: 'save' }).click();
    await page.mouse.move(0, 0);
  },
  'home-anon--hover-sidebar': (page) => page.locator('[data-part="sidebar-link-1"]').hover(),
  'home-anon--hover-logo': (page) => page.getByText('Beauty.').hover(),
  'index-anon--hover': (page) => page.getByRole('link', { name: 'CHANNEL 1' }).hover(),
  'profile_edit-user--number': async (page) => {
    await page.getByRole('spinbutton').fill('7');
    await page.getByRole('spinbutton').blur();
  },
  'profile_edit-user--file': async (page) => {
    await page.getByRole('spinbutton').fill('7');
    await page
      .getByLabel('avatar file')
      .setInputFiles({ name: 'a.png', mimeType: 'image/png', buffer: PIXEL });
    await page.getByRole('spinbutton').blur();
  },
  'profile_edit-user--hover-track': (page) => page.locator('[data-part="track-1"]').hover(),
  'profile_edit-user--checked': async (page) => {
    await page.locator('[data-part="track-1"]').click();
    await page.mouse.move(0, 0);
  },
};

async function open(page: Page, scene: string): Promise<void> {
  await page.route('**/sample/*', (route) => {
    const name = new URL(route.request().url()).pathname.split('/').pop() ?? '';
    return IMAGES === undefined
      ? route.fulfill({ contentType: 'image/png', body: PIXEL })
      : route.fulfill({ path: join(IMAGES, name) });
  });
  await page.goto(`/tests/design/index.html?scene=${scene.split('--')[0] ?? ''}`);
  await expect(page.locator('main')).toBeVisible();
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all([...document.images].map((image) => image.decode().catch(() => undefined)));
  });
  await STATES[scene]?.(page);
}

async function measure(page: Page, part: string): Promise<Measured | null> {
  const element = page.locator(`[data-part="${part}"]`);
  if ((await element.count()) !== 1) {
    return null;
  }
  return element.evaluate((node) => {
    const { x, y, width, height } = node.getBoundingClientRect();
    const style = getComputedStyle(node);
    return {
      box: [x, y, width, height],
      fontSize: style.fontSize,
      color: style.color,
      background: style.backgroundColor,
    };
  });
}

function differences(part: string, old: Measured, now: Measured): [string, string][] {
  const found: [string, string][] = [];
  const off = old.box.map((value, index) => (now.box[index] ?? 0) - value);
  if (off.some((delta) => Math.abs(delta) > TOLERANCE)) {
    found.push(['box', `x/y/w/h off by ${off.map((delta) => delta.toFixed(1)).join(' ')}`]);
  }
  const styles = TEXT.test(part) ? (['fontSize', 'color', 'background'] as const) : ([] as const);
  for (const property of styles) {
    if (now[property] !== old[property]) {
      found.push([property, `${old[property]} became ${now[property]}`]);
    }
  }
  return found;
}

for (const [size, scenes] of Object.entries(BASELINE)) {
  const [width = 0, height = 0] = size.split('x').map(Number);

  test.describe(size, () => {
    test.use({ viewport: { width, height } });

    for (const [scene, parts] of Object.entries(scenes)) {
      test(scene, async ({ page }) => {
        await open(page, scene);

        const unexpected: string[] = [];
        for (const [part, old] of Object.entries(parts)) {
          const now = await measure(page, part);
          const found: [string, string][] =
            now === null ? [['box', 'missing']] : differences(part, old, now);
          for (const [property, text] of found) {
            const id = `${scene}:${part}:${property}`;
            if (!DEVIATIONS.some(({ match }) => match.test(id))) {
              unexpected.push(`${part} ${property}: ${text}`);
            }
          }
        }
        if (SHOTS !== undefined) {
          mkdirSync(join(SHOTS, size), { recursive: true });
          await page.screenshot({ path: join(SHOTS, size, `${scene}.png`) });
        }

        expect(unexpected).toEqual([]);
      });
    }
  });
}
