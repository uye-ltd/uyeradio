# Getting Started

## Requirements

[mise](https://mise.jdx.dev/) installs the pinned Node.js and pnpm from `mise.toml`.

```bash
mise install
pnpm install
pnpm dev           # http://127.0.0.1:8021; /api and /auth go to FastAPI on 8020, /stream to Icecast on 8023
```

Activate mise in your shell (`eval "$(mise activate zsh)"` in `~/.zshrc`) so `pnpm` and `node` are on `PATH`.

Set `DEV_API_PROXY_TARGET` (`/api`, `/auth`) or `DEV_STREAM_PROXY_TARGET` (`/stream`) in `.env` to proxy elsewhere, or `APP_ENABLE_MOCKS=true` to serve the API from MSW without a backend.

## Commands

| Command                                                             | Purpose                                                                                                |
| ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `pnpm dev`                                                          | Dev server with HMR                                                                                    |
| `pnpm build`                                                        | Type check and production bundle in `dist/`                                                            |
| `pnpm preview`                                                      | Serve `dist/` locally                                                                                  |
| `pnpm check`                                                        | Format check, type check, ESLint, Stylelint, Steiger, knip, API client check, unit tests with coverage |
| `pnpm fmt` / `pnpm fmt:check`                                       | Prettier                                                                                               |
| `pnpm lint` / `pnpm lint:css` / `pnpm lint:arch` / `pnpm lint:dead` | ESLint / Stylelint / Steiger / knip                                                                    |
| `pnpm typecheck`                                                    | CSS module types and `tsc -b`                                                                          |
| `pnpm test` / `pnpm test:fast` / `pnpm test:watch`                  | Vitest with coverage / without coverage / watch                                                        |
| `pnpm test:e2e`                                                     | Playwright against the production build                                                                |
| `pnpm api:generate` / `pnpm api:check`                              | Export the server schema and regenerate the API client / fail when either is stale (needs `uv`)        |
| `pnpm gen`                                                          | Scaffold a slice or a shared UI component                                                              |
| `pnpm deps:audit`                                                   | Audit production dependencies                                                                          |

## Commits

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/); the repository's `commit-msg` hook checks them with the commitlint config in this package (`commitlint.config.ts`).
