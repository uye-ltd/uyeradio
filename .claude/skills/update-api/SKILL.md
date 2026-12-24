---
name: update-api
description: Change or extend the backend API contract (client/openapi/openapi.json), regenerate the typed client, and update adapters, mocks, and tests. Use when an endpoint, request, or response shape changes or a new endpoint is needed.
---

# Update the API contract

Work in `client/`: run every command there (`cd client`) or with `pnpm --dir client`. Paths below are relative to `client/`.

1. Change the endpoint in `server/` first; `client/openapi/openapi.json` is the server's exported schema (`python -m app.openapi`, run by `pnpm api:generate`). Keep the `operationId` names stable; they become the SDK function names.
2. Regenerate the client. Never edit `src/shared/api/generated/` by hand:
   ```bash
   pnpm api:generate
   ```
3. Update the entity adapter in `src/entities/<entity>/api/`. Map DTOs to domain types and API errors (`isApiError(error, 404)` from `shared/api/errors.ts`; export it from `@/shared/api`) to domain errors. Extend the port in `model/repository.ts` and the fake in `tests/support/<entity>.ts` when the behavior changes.
4. Update `src/shared/mocks/handlers.ts` and the entity's mock data so MSW implements the new contract.
5. Extend the port contract suite (`describe<Entity>RepositoryContract`) for the new behavior. It runs against the fake and against the HTTP adapter with MSW.
6. Run `pnpm check`; it includes `pnpm api:check`. Run `pnpm test:e2e` too when user flows change.
7. Report the checks you ran and propose a one-line Conventional Commit message (`feat(api): ...`). Do not commit.
