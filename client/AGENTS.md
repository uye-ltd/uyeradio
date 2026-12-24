# AGENTS.md

This file describes repository conventions for coding agents. Each layer in `src/` has its own `AGENTS.md` with the rules for that layer; read it before editing files there.

## Project Overview

The uyeradio web interface: a React single-page application served in production by an nginx image that also proxies the API. It uses Feature-Sliced Design with ports and adapters, TanStack Router and Query, an API client generated from OpenAPI, CSS Modules with design tokens on Base UI primitives, and runtime configuration from `/config.js`.

Package: `uyeradio-client` | Entry point: `src/app/main.tsx` | Tooling: Node 24 LTS and pnpm 12 pinned in `mise.toml`

## Commands

Tool versions come from `mise.toml` (`mise install`). Every task is a pnpm script.

```bash
pnpm install --frozen-lockfile   # install
pnpm dev                         # dev server on 127.0.0.1:8021, proxying /api and /auth to FastAPI (8020), /stream to Icecast (8023)
pnpm check                       # fmt:check, typecheck, lint, lint:css, lint:arch, lint:dead, api:check, test (coverage)

pnpm fmt / pnpm fmt:check        # Prettier
pnpm typecheck                   # CSS module types + tsc -b (app, tests, node configs)
pnpm lint                        # ESLint: types, React, a11y, imports, FSD boundaries
pnpm lint:css                    # Stylelint: tokens only, camelCase classes
pnpm lint:arch                   # Steiger: FSD structure
pnpm lint:dead                   # knip: unused files, exports, and dependencies
pnpm test                        # Vitest with 90% coverage thresholds
pnpm test:fast                   # Vitest without coverage
pnpm test:e2e                    # Playwright against the production build (needs `pnpm exec playwright install chromium`)
pnpm test:design                 # compare the pages with the original's measured layout (see ../docs/agents/design-system.md)
pnpm build                       # typecheck + production bundle
pnpm api:generate / api:check    # export openapi/openapi.json from ../server (uv) and regenerate the client / verify both are current without writing
pnpm gen                         # scaffold a slice or shared UI component (plop)
pnpm deps:audit                  # audit production dependencies
```

## Dependencies

- Put packages imported by application code in `dependencies`. Put tools, test libraries, devtools, and MSW in `devDependencies`.
- Change dependencies only with `pnpm add` and `pnpm remove`, so `package.json` and `pnpm-lock.yaml` change together. Never edit the lockfile by hand. Verify with `pnpm install --frozen-lockfile`.
- Import only packages declared in `package.json`. ESLint (`import-x/no-extraneous-dependencies`) rejects transitive packages.
- Raise a dependency's lower bound when code needs a newer API; the lockfile does not check lower bounds.
- `pnpm-workspace.yaml` holds `minimumReleaseAge` (new versions wait a week), allowed install scripts, peer-range exceptions, and security `overrides` for transitive packages. Each entry has a comment explaining why; keep it that way.
- TypeScript stays on 6.0 until typescript-eslint supports 7.x.
- `@commitlint/*` stay here for the repository `commit-msg` hook (`pnpm --dir client exec commitlint`); `knip.json` ignores `@commitlint/cli` for that reason.

## Change Workflow

- Inspect `git status` before editing. Preserve existing uncommitted changes and limit edits to the requested task.
- Run `pnpm check` after code changes. Also run `pnpm test:e2e` after changing routes, pages, the build, or `index.html`.
- Do not lower coverage thresholds, disable or downgrade lint rules, relax boundaries or Steiger rules, or add suppressions (`eslint-disable`, `@ts-expect-error`, `stylelint-disable`) only to pass checks. A necessary suppression names the rule and gives a reason: `// eslint-disable-next-line rule -- reason`.
- Use non-rewriting checks (`pnpm fmt:check`, `pnpm lint`) for verification. Run `pnpm fmt` or `eslint --fix` only when you intend to edit files. The pre-commit hook rewrites staged files.
- Do not edit generated files: `src/shared/api/generated/` (run `pnpm api:generate`) and `*.module.d.css.ts` (run `pnpm css:types`).
- Report which checks ran, which were skipped, and why. `pnpm test:fast` is not the full suite: CI also runs the build, the audit, E2E against the preview server and the image, and Trivy.
- When changing runtime settings, update `src/shared/config/schema.ts` (with `.describe()`), `.env.example`, `docs/configuration.md`, and, if the key set changes, check that `pnpm config:keys` lists it (the nginx entrypoint `nginx/40-runtime-config.sh` renders `/config.js` from that list). Tests check that `.env.example` covers every setting.
- Keep `.env` and secrets untracked. Every setting in the config schema reaches the browser; never put secrets in them.

## Architecture

Read `docs/architecture.md`. In short:

- Layers, from top to bottom: `app` → `pages` → `widgets` → `features` → `entities` → `shared`. A module imports only from lower layers, never from another slice in the same layer, and only through the slice's `index.ts` (`@/entities/<entity>`, never `@/entities/<entity>/model/<entity>`). Inside a slice, use relative imports.
- Entities own the domain types and a repository port (`model/`) and an HTTP adapter (`api/`). Features and widgets read the port through context (`use<Entity>Repository()`). `app/composition/dependencies.ts` is the composition root.
- Only `shared/api` touches the generated SDK. Only `app` and `pages` import the router. Only `model` segments import Zustand. Only `shared/mocks`, `shared/mock-worker`, and tests import MSW. ESLint enforces each of these rules.
- Server state lives in TanStack Query: query options in `entities/*/model`, mutations in `features/*/model`, invalidated through query keys. URL state lives in the router. Zustand is only for client-only state.
- A `.tsx` module exports only components (and types), so Fast Refresh keeps state; put hooks, contexts, and helpers in `.ts` files (`repository-context.ts`). ESLint (`react-refresh`) enforces this.
- The look is described in [`../docs/agents/design-system.md`](../docs/agents/design-system.md) and [`styling.md`](../docs/agents/styling.md); read them before changing markup or CSS.
- Styles are CSS Modules next to the component, using tokens from `src/app/styles/tokens.css`. Accessible behavior comes from Base UI primitives in `shared/ui`.
- To add code, run `pnpm gen` first, then follow the "Adding code" section of `docs/architecture.md`. Register routes in `app/router/router.tsx`.

### Configuration

`src/shared/config/schema.ts` validates `window.__APP_CONFIG__`, which `/config.js` sets from the `APP_*` variables named in the schema; other `APP_*` variables are not published. The dev and preview servers build `/config.js` from `.env` (`scripts/runtime-config.ts`); in production the nginx image entrypoint (`nginx/40-runtime-config.sh`) renders it from the container's `APP_*` environment, using the keys `pnpm config:keys` writes to `dist-meta/config-keys.json`. `readAppConfig()` runs once in `main.tsx`; components receive configuration through dependencies, never by reading globals.

### Logging and errors

Use the `Logger` port (`useLogger()` in components, injected elsewhere). `no-console` is an error outside the logger. Throw domain errors (`<Entity>NotFoundError`) from adapters. Show failures with `ErrorState`; route render errors reach `RouteError`.

## Testing

- Tests live in `tests/`: unit tests in `tests/unit/` at the path of the code under test (`tests/unit/shared/api/client.test.ts`), script tests in `tests/scripts/`, Playwright specs in `tests/e2e/`. Shared helpers, per-entity fakes, and port contracts are in `tests/support/` (`@tests/support`, `@tests/support/<entity>`). Unit tests import code through `@/…`, internals included; production code never imports `tests/`.
- Query by role and accessible name. Use the in-memory fake for ports, and MSW (`server.use(...handlers)`) when the HTTP adapter is under test. Unhandled requests and unexpected `console.warn`/`console.error` calls fail tests.
- Tests run in random order. Do not depend on shared mutable state; reset stores and storage in `afterEach`.
- A new adapter for a port must pass that port's `describe<Port>Contract()`.
- E2E specs import `test` from `tests/e2e/fixtures.ts`, which fails a test on browser console errors.

## Commit Handoff

- Do not create or amend commits, tags, or releases on the user's behalf.
- After completing and verifying a meaningful, self-contained part of the work, pause before starting the next part.
- At each pause, send the user a one-line English Conventional Commit message for the completed work. Resume when the user asks you to continue.

## Documentation and Comments

- Write documentation and comments in English. Keep them short and factual. Describe each entity's purpose without editorial commentary or tutorials.
- Give exported functions, components, classes, and interfaces a one-line TSDoc comment (`/** ... */`) that describes their purpose. Do not repeat names, parameters, or types. Tests are exempt.
- Do not add file header comments. Put module behavior and important details in `docs/` or the layer's `AGENTS.md`.
- Keep inline comments only for non-obvious behavior or decisions. Put a short comment on the line it explains; otherwise place it immediately above.
- Prefer clearer names and more precise types over comments that restate code.
