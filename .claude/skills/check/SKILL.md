---
name: check
description: Run the client's full local verification suite (format, types, lint, CSS, architecture, unit tests with coverage, optionally E2E and build) and report results. Use before handing work back or when asked to verify changes.
---

# Verify changes

Run these in `client/` (`cd client` or `pnpm --dir client ...`) in order and stop at the first failure to fix it:

```bash
pnpm check              # fmt:check, typecheck, lint, lint:css, lint:arch, lint:dead, api:check, test (90% coverage)
pnpm test:e2e           # when routes, pages, index.html, or the build changed (needs `pnpm exec playwright install chromium`)
pnpm build              # when vite.config.ts, dependencies, or entry points changed
```

Rules:

- Fix causes, not symptoms. Do not lower thresholds, disable rules, relax boundaries, or add suppressions to pass. A necessary suppression needs `-- reason`.
- Formatting failures: run `pnpm fmt` and check the diff.
- Boundary errors (`boundaries/dependencies`, `no-restricted-imports`): move the code to the correct layer or import through the slice's `index.ts`. See `client/docs/architecture.md`.
- When `server/` changed too, also run `uv run poe check` in `server/`.

Report a table of each command, whether it passed, failed, or was skipped, and why it was skipped. Then propose a one-line Conventional Commit message. Do not commit.
