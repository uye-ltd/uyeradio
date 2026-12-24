import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';

import { appConfigSchema } from '../src/shared/config/schema.ts';

const OUTPUT_PATH = 'dist-meta/config-keys.json';

// The nginx image reads this list at start to decide which `APP_*` variables reach `/config.js`.
const json = `${JSON.stringify(Object.keys(appConfigSchema.shape).sort())}\n`;
mkdirSync(dirname(OUTPUT_PATH), { recursive: true });
writeFileSync(OUTPUT_PATH, json);
process.stdout.write(json);
