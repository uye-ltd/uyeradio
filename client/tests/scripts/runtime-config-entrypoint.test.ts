import { spawnSync } from 'node:child_process';
import { copyFileSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { afterEach, describe, expect, it } from 'vitest';

import { appConfigSchema } from '@/shared/config/schema';

import { renderRuntimeConfig } from '../../scripts/runtime-config';
import { readSecurityHeaders } from '../../scripts/security-headers';

const SCRIPT = 'nginx/40-runtime-config.sh';

const directories: string[] = [];

afterEach(() => {
  for (const directory of directories.splice(0)) {
    rmSync(directory, { recursive: true, force: true });
  }
});

/** Runs the container entrypoint script in an environment holding only `env`. */
function runEntrypoint(env: Record<string, string>): {
  status: number | null;
  output: (file: string) => string;
} {
  const directory = mkdtempSync(join(tmpdir(), 'runtime-config-'));
  directories.push(directory);
  writeFileSync(
    join(directory, 'config-keys.json'),
    JSON.stringify(Object.keys(appConfigSchema.shape).sort()),
  );
  copyFileSync('nginx/server.conf.template', join(directory, 'default.conf.template'));
  copyFileSync(
    'nginx/security-headers.conf.template',
    join(directory, 'security-headers.conf.template'),
  );
  const result = spawnSync('sh', [SCRIPT], {
    env: {
      PATH: process.env['PATH'] ?? '',
      RUNTIME_CONFIG_ETC: directory,
      RUNTIME_CONFIG_OUT: directory,
      API_UPSTREAM: 'http://api:8020',
      NGINX_RESOLVER: '127.0.0.11',
      ...env,
    },
  });
  return {
    status: result.status,
    output: (file) => readFileSync(join(directory, file), 'utf8'),
  };
}

describe('container runtime config entrypoint', () => {
  it('renders the same config.js as the dev server', () => {
    const env = {
      APP_LOG_LEVEL: 'debug',
      APP_API_BASE_URL: 'https://api.example.com/',
      APP_ENABLE_MOCKS: '',
      APP_LOG_FORMAT: 'multi\nline\ttab "quote" \\back </script> ünïcode',
    };

    const { status, output } = runEntrypoint(env);

    expect(status).toBe(0);
    expect(output('config.js')).toBe(renderRuntimeConfig(env));
  });

  it('publishes schema settings only', () => {
    const { output } = runEntrypoint({ APP_TOKEN: 'secret' });

    expect(output('config.js')).toBe('window.__APP_CONFIG__ = {};\n');
  });

  it('renders the upstream and keeps nginx variables', () => {
    const conf = runEntrypoint({}).output('conf/default.conf');

    expect(conf).toContain('set $api_upstream http://api:8020;');
    expect(conf).toContain('try_files $uri /index.html;');
  });

  it('allows the API origin in connect-src', () => {
    expect(runEntrypoint({}).output('security-headers.conf')).toContain(
      readSecurityHeaders()['Content-Security-Policy'],
    );
    expect(
      runEntrypoint({ APP_API_BASE_URL: 'https://api.example.com/' }).output(
        'security-headers.conf',
      ),
    ).toContain("connect-src 'self' https://api.example.com;");
  });

  it.each([
    ['', true],
    ['http://localhost:8000', true],
    ['https://api.example.com/', true],
    ['https://[::1]:8443', true],
    ['https://[::1]', true],
    ['http://localhost:080/', true],
    ['https://api.example.com:65535', true],
    ['https://api.example.com:65536', false],
    ['https://api.example.com:0', false],
    ['https://api.example.com:', false],
    ['api.example.com', false],
    ['ftp://api.example.com', false],
    ['https://api.example.com/v1', false],
    ['https://api.example.com?x=1', false],
    ['https://api.example.com#x', false],
    ['https://api.example.com; script-src *', false],
    ['https://api.example.com\nhttps://evil.example', false],
  ])('validates APP_API_BASE_URL=%j like the browser schema', (url, valid) => {
    const { status } = runEntrypoint({ APP_API_BASE_URL: url });

    expect(status === 0).toBe(valid);
    expect(appConfigSchema.safeParse({ API_BASE_URL: url }).success).toBe(valid);
  });
});
