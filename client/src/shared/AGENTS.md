# shared layer

Infrastructure without business knowledge. It has segments instead of slices, and each segment has its own `index.ts`.

| Segment        | Contents                                                                                                                                                      |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `api/`         | `createApiClient()`, `ApiError`, and the generated SDK, types, and Zod schemas (`generated/`, never edited by hand)                                           |
| `config/`      | The runtime config schema and `readAppConfig()`. Document each new key with `.describe()` and in `.env.example`                                               |
| `lib/<name>/`  | Framework helpers: `logger` (the `Logger` port), `react` (`createRequiredContext`), `web-vitals`                                                              |
| `ui/`          | The design-system components: CSS Modules over Base UI primitives, tokens only, accessible names required. Components use tokens from `app/styles/tokens.css` |
| `mocks/`       | MSW handlers and in-memory data implementing `openapi/openapi.json` (shared by dev, tests, and E2E)                                                           |
| `mock-worker/` | Browser-only MSW startup, loaded lazily when `APP_ENABLE_MOCKS=true`                                                                                          |

- Shared code must not import any higher layer or name business concepts, except `mocks`, which mirrors the API contract.
- When the API contract changes: change the server routes, run `pnpm api:generate` (it exports `openapi/openapi.json` from `../server`), update the entity adapters and `mocks/handlers.ts`, then run `pnpm check`.
