import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

const read = (file: string): string =>
  readFileSync(resolve(import.meta.dirname, '../..', file), 'utf8');

const miseTool = (name: string): string | undefined =>
  new RegExp(`^${name} = "([^"]+)"`, 'm').exec(read('mise.toml'))?.[1];

const packageJson = JSON.parse(read('package.json')) as {
  packageManager: string;
  engines: { node: string };
};

// Dependabot updates package.json and the Dockerfile but not mise.toml.
describe('pinned tool versions', () => {
  it('uses the mise.toml Node version as the engines lower bound', () => {
    expect(packageJson.engines.node).toBe(`>=${String(miseTool('node'))}`);
  });

  it('uses the mise.toml pnpm version as the package manager', () => {
    expect(packageJson.packageManager).toBe(`pnpm@${String(miseTool('pnpm'))}`);
  });

  it('builds the image with the mise.toml Node and pnpm versions', () => {
    const dockerfile = read('Dockerfile');

    expect(/^FROM node:([\d.]+)-/m.exec(dockerfile)?.[1]).toBe(miseTool('node'));
    expect(/pnpm@([\d.]+)/.exec(dockerfile)?.[1]).toBe(miseTool('pnpm'));
  });
});
