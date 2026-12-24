# Architecture

The source follows [Feature-Sliced Design](https://feature-sliced.design/) (FSD 2.1). Domain code depends on ports, and the composition root in `app` binds the ports to adapters, as in a clean architecture.

## Layers

A layer may import only the layers below it. Inside a layer, a slice cannot import another slice.

The one exception is entities: when one entity needs another (a saved track shows its channel), the provider exposes a separate public API for that consumer in `entities/<provider>/@x/<consumer>.ts`, and the consumer imports `@/entities/<provider>/@x/<consumer>`. Export only what the consumer needs, and prefer composing entities in a higher layer.

| Layer    | Location                  | Responsibility                                                                       | May import                          |
| -------- | ------------------------- | ------------------------------------------------------------------------------------ | ----------------------------------- |
| App      | `src/app/`                | Entry point, composition root, router, layouts, global styles                        | All layers                          |
| Pages    | `src/pages/<page>/`       | Route screens composed from widgets and features                                     | Widgets, features, entities, shared |
| Widgets  | `src/widgets/<widget>/`   | Self-contained UI blocks, for example a list with its actions                        | Features, entities, shared          |
| Features | `src/features/<feature>/` | User interactions: forms, mutations, toggles                                         | Entities, shared                    |
| Entities | `src/entities/<entity>/`  | Domain model, repository port, HTTP adapter, query options, entity UI                | Shared                              |
| Shared   | `src/shared/<segment>/`   | Infrastructure without business knowledge: API client, config, logger, UI kit, mocks | Shared                              |

Slices use the standard segments: `ui` (components and styles), `model` (types, state, hooks, query options), `api` (adapters for remote data), `lib` (helpers). Each slice exposes its public API through `index.ts`, and every other module imports from it, for example `@/entities/<entity>`.

`shared` has no slices. Each segment (`api`, `config`, `ui`, `mocks`, `mock-worker`) and each `shared/lib/<name>` has its own `index.ts`.

## Enforcement

| Check                                      | Command          | What it enforces                                                                                                                                                            |
| ------------------------------------------ | ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `eslint-plugin-boundaries`                 | `pnpm lint`      | Layer direction, no cross-slice imports except entity `@x`, imports only through `index.ts`, packages per layer                                                             |
| `no-restricted-imports`                    | `pnpm lint`      | No deep imports such as `@/entities/<entity>/model/<entity>`                                                                                                                |
| `import-x`                                 | `pnpm lint`      | No cycles, no undeclared or transitive packages, top-level `import type`, named exports only, import order (packages, `@/`, parent, sibling, CSS module last; names sorted) |
| `react-refresh`                            | `pnpm lint`      | `.tsx` modules export only components, so Fast Refresh keeps state                                                                                                          |
| `check-file`                               | `pnpm lint`      | Kebab-case file and folder names in `src`, `tests`, and `scripts` (CSS modules included; `@x` allowed)                                                                      |
| Steiger (`@feature-sliced/steiger-plugin`) | `pnpm lint:arch` | FSD conventions: public APIs, segment names, layer structure                                                                                                                |
| Stylelint                                  | `pnpm lint:css`  | Design tokens for colors, spacing, radii, type, weights, opacity, and z-index; no `!important` or `.parent button` selectors; camelCase class names                         |
| knip                                       | `pnpm lint:dead` | No unused files, exports, or dependencies (`knip.json`)                                                                                                                     |

Package restrictions:

| Package                   | Allowed in                                  |
| ------------------------- | ------------------------------------------- |
| `@tanstack/react-router`  | `app`, `pages`                              |
| Router and Query devtools | `app` (development builds only)             |
| `msw`                     | `shared/mocks`, `shared/mock-worker`, tests |
| `zustand`                 | `model` segments                            |
| `@hey-api/*`              | `shared/api`                                |

## Ports and adapters

An entity follows this layout (`pnpm gen` scaffolds it):

```
entities/<entity>/
  model/<entity>.ts                 domain type and errors (<Entity>NotFoundError)
  model/repository.ts               <Entity>Repository port
  model/repository-context.ts       <Entity>RepositoryProvider, use<Entity>Repository()
  model/queries.ts                  <entity>Keys, <entity>Queries (TanStack Query options)
  api/http-<entity>-repository.ts   createHttp<Entity>Repository(client): the HTTP adapter
  ui/<entity>-card.tsx              presentational component
  index.ts                          public API
```

- Features and widgets read the port with `use<Entity>Repository()` and never see HTTP types.
- The adapter is the only code that calls the generated SDK. It maps `404` responses to `<Entity>NotFoundError`.
- `app/composition/dependencies.ts` builds the API client (`AppDependencies.apiClient`) and the repositories. `AppProviders` puts them into context.
- Tests swap in an in-memory fake from `tests/support/<entity>.ts`. `describe<Entity>RepositoryContract()` runs the same behavior suite against the fake and against the HTTP adapter with MSW handlers, so the fake cannot drift from the real adapter.

## State

| Kind         | Tool                                    | Where                                                                |
| ------------ | --------------------------------------- | -------------------------------------------------------------------- |
| Server state | TanStack Query                          | Query options in `entities/*/model`, mutations in `features/*/model` |
| URL state    | TanStack Router (params, search params) | Route definitions in `app/router`                                    |
| Client state | Zustand                                 | Stores in `model` segments                                           |

Do not copy server data into Zustand. Invalidate query keys after a mutation (`<entity>Keys.all`).

## API client

`openapi/openapi.json` is the contract, exported from the server by `pnpm api:export` (`uv run --project ../server python -m app.openapi`; Prettier ignores the file). `pnpm api:generate` exports it and runs `@hey-api/openapi-ts` into `src/shared/api/generated/`, producing types, an SDK, and Zod schemas. The SDK validates responses at runtime. The schema and generated code are committed, and CI fails when either is out of date: `pnpm api:check` exports the schema and generates the client into a temporary directory and compares both, without touching the committed files.

`createApiClient()` in `shared/api` adds an `X-Request-ID` header to every request. It throws error responses as `ApiError`, which carries RFC 9457 problem details, and failed `fetch` calls as `NetworkError`. Response validation errors are rethrown unchanged. `getErrorMessage()` turns any of them into text for the user; never render `error.message` directly.

The contract comes from the server. MSW handlers in `shared/mocks` implement it, with a mock backend that holds the state, the event stream, and a silent stream. The gateway's `POST /auth/logout` is outside the schema.

## Session, live data, and player

- `GET /api/v1/me` tells a visitor (`401`), a refused name (`403 username_required`, `409 username_taken`), and a listener apart. Logins and registrations are navigations to `/auth/login` and `/auth/register` with `next`.
- `login_error` in the address is shown once and removed; nothing starts a login by itself.
- The channel list is one query; `useChannelFeed()` in the root layout writes the server-sent events into it.
- The player (`features/play-channel`) is created in the composition root, so it outlives the pages. It connects on `play`, drops the request on `stop`, reconnects with backoff after an error, an end, or 10 seconds of silence, and feeds Media Session. The volume and the saved play of each channel are kept in `localStorage`.
- A framed route whose channel or listener does not exist renders `Missing`, which shows the 404 page in place of the frame without unmounting the application.

## Errors and logging

- Invalid or missing runtime configuration (`/config.js`, rendered in production by the nginx entrypoint from `APP_*` variables) stops startup and shows the message on the page.
- Route render errors show `RouteError` and are logged. Uncaught render errors go to the logger through `createRoot` options.
- Queries retry once, and only after transient failures (`isTransientError()`: no response, `408`, `429`, or `5xx`). Failed queries and mutations are logged by the query client caches. Show mutation failures inline.
- `shared/lib/logger` defines the `Logger` port, with console, JSON, and no-op implementations. To send logs to an error-tracking service, implement the port and wire it in `app/main.tsx`.
- Web Vitals are reported through the logger at `debug` level (`APP_LOG_LEVEL=debug` shows them).

## Adding code

Generate the structure with `pnpm gen` (plop), then fill it in. Each layer gets a starting point that passes `pnpm check`, with tests in `tests/unit/<layer>/<slice>/`. Typecheck, ESLint, Stylelint, Steiger, and the generated tests pass at once; knip reports the new slice as unused until something imports it, and an entity's `index.ts` may need `eslint --fix` to sort its exports:

| Layer      | Generated                                                                                               |
| ---------- | ------------------------------------------------------------------------------------------------------- |
| `entities` | Type, repository port with provider and hook, query keys and options, a card component, and their tests |
| `features` | A `useMutation` hook and a button that runs it and shows failures with `getErrorMessage()`              |
| `widgets`  | A component                                                                                             |
| `pages`    | A `<name>-page` component with its `h1`                                                                 |
| shared UI  | A component exported from `@/shared/ui`                                                                 |

1. Put domain types, the port, and query options in `entities/<name>/model`, and the adapter in `entities/<name>/api`. Add it to the composition root.
2. Put interactions in `features/<verb>-<noun>/` and composite blocks in `widgets/<name>/`.
3. Add the page in `pages/<name>/` and register the route in `app/router/router.tsx` with a `head` title. Use `lazyRouteComponent` for pages that are not needed on first load. To fetch in parallel with the page chunk, prefetch the entity's query options in the route `loader` and swallow errors, so the widget shows them. The router context is `AppDependencies`, so a loader reads `context.<name>Repository` without extra wiring.
4. Export only what other layers need from `index.ts`.
