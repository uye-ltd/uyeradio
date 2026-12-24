import { fileURLToPath } from 'node:url';

import babel from '@rolldown/plugin-babel';
import react, { reactCompilerPreset } from '@vitejs/plugin-react';
import { msw } from 'msw/vite';
import { defineConfig, loadEnv } from 'vite';

import { escapeHtml } from './scripts/html.ts';
import { runtimeConfigPlugin } from './scripts/runtime-config.ts';
import { readSecurityHeaders } from './scripts/security-headers.ts';
import { APP_NAME } from './src/shared/config/app-name.ts';

export default defineConfig(({ mode }) => {
  // Backends of the dev server unless `APP_ENABLE_MOCKS=true`: FastAPI, which also plays the
  // gateway for `/auth`, and Icecast.
  const devEnv = loadEnv(mode, process.cwd(), 'DEV_');
  const apiProxyTarget = devEnv['DEV_API_PROXY_TARGET'] ?? 'http://127.0.0.1:8020';
  const streamProxyTarget = devEnv['DEV_STREAM_PROXY_TARGET'] ?? 'http://127.0.0.1:8023';

  // What the production nginx sends.
  const securityHeaders = readSecurityHeaders();

  return {
    plugins: [
      react(),
      // React Compiler memoization adds branches that distort test coverage; tests run uncompiled.
      mode === 'test' ? null : babel({ presets: [reactCompilerPreset()] }),
      runtimeConfigPlugin(securityHeaders),
      {
        name: 'app-name',
        transformIndexHtml: (html) => html.replaceAll('%APP_NAME%', escapeHtml(APP_NAME)),
      },
      // Serves and emits the MSW worker script; mocks start only when `APP_ENABLE_MOCKS` is true.
      msw({ mode: 'worker-only' }),
    ],
    resolve: {
      alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    },
    // `APP_*` values are read at runtime from `/config.js`, never baked into the bundle.
    envPrefix: 'VITE_',
    server: {
      host: '127.0.0.1',
      port: 8021,
      strictPort: true,
      // Events pass unbuffered: the server does not compress them, and the proxy streams.
      proxy: {
        '^/(api|auth)/': { target: apiProxyTarget, changeOrigin: true },
        '^/stream/': {
          target: streamProxyTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/stream/, ''),
        },
      },
    },
    // The preview serves the build alone, without the dev server's proxy.
    preview: { port: 4173, strictPort: true, headers: securityHeaders, proxy: {} },
    build: {
      target: 'es2024',
      // Set to 'hidden' when an error tracker uploads source maps; the server package then must not ship them.
      sourcemap: false,
      rolldownOptions: {
        output: {
          // Long-lived vendor chunks keep their hash across application releases.
          codeSplitting: {
            groups: [
              { name: 'react', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ },
              { name: 'tanstack', test: /node_modules[\\/]@tanstack[\\/]/ },
            ],
          },
        },
      },
    },
  };
});
