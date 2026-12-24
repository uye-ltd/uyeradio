# Dependencies

- Put runtime imports in `[project].dependencies` and development tools in the `dev` group. There are no extras.
- Change dependencies through uv (`uv add`, `uv remove`) so `pyproject.toml` and `uv.lock` change together. Verify the lock with `uv sync --locked --all-groups`.
- Raise a direct dependency's lower bound when code needs a newer API. The locked environment does not check declared lower bounds; run `uv run --resolution lowest-direct pytest` when they matter.
- Do not import packages that are installed only as transitive dependencies. The "Transitive dependencies are not imported directly" contract enforces this; add a package's import name there when a new transitive dependency appears in `uv.lock`.
- Security floors for transitive dependencies go in `[tool.uv] constraint-dependencies`.
- Use the project environment for tools. Do not install packages manually into `.venv` or treat local installations as declared dependencies.
- `[tool.mypy] files` lists only existing directories (mypy fails on a missing path).
- The uv build backend loads `app` from `src/` (`[tool.uv.build-backend]`, `module-name = "app"`, `module-root = "src"`). `src/app/py.typed` marks the package as typed (PEP 561). See the [build backend notes](../notes.md#build-backend).
- `poe audit` exports all locked groups to `requirements-audit.txt` (untracked) and runs pip-audit on it; raise `constraint-dependencies` floors only as the audit requires. An `--ignore-vuln` needs the user's approval, a reason in `pyproject.toml`, and removal once a fixed release exists.
