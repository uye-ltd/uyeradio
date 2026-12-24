import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import {
  diffDirectories,
  exportServerSchema,
  generateApiClient,
  GENERATED_DIR,
  SCHEMA_PATH,
} from './api-client.ts';

const outputDir = mkdtempSync(join(tmpdir(), 'api-client-'));
try {
  const schemaPath = join(outputDir, 'openapi.json');
  exportServerSchema(schemaPath);
  const schemaFresh = readFileSync(schemaPath, 'utf8') === readFileSync(SCHEMA_PATH, 'utf8');

  const clientDir = join(outputDir, 'generated');
  await generateApiClient(clientDir);
  // Expected: freshly generated; actual: committed.
  const differences = diffDirectories(clientDir, GENERATED_DIR);

  if (!schemaFresh) {
    console.error('openapi/openapi.json is out of date with the server. Run `pnpm api:generate`.');
    process.exitCode = 1;
  }
  if (differences.length > 0) {
    console.error(
      `The API client is out of date with openapi/openapi.json. Run \`pnpm api:generate\`.\n${differences.join('\n')}`,
    );
    process.exitCode = 1;
  }
  if (process.exitCode !== 1) {
    console.log('The OpenAPI schema and the API client are up to date.');
  }
} finally {
  rmSync(outputDir, { recursive: true, force: true });
}
