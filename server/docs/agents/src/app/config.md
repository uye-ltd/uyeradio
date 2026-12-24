# Config

- `src/app/config/settings.py` defines `Settings` (Pydantic Settings): defaults in code, `UYERADIO_*` environment variables, and `.env`. Nested sections use `__` (`UYERADIO_DATABASE__URL`).
- `database.url` (runtime DSN, required at startup) and `database.migration_url` (owner DSN for migrations; the runtime DSN when unset) are `SecretStr`, because DSNs carry passwords.
- Every field needs a `description`; a test enforces it.
- Every setting must appear in `.env.example`; a test enforces it. Also update README when a setting is public.
- `create_app()` owns one settings instance and lifespan binds it through a FastAPI dependency provider. Do not read the environment elsewhere or keep module-level mutable settings.
- `app.config` imports nothing from the other application packages; import-linter enforces it.
- A setting that holds a credential is a `SecretStr | None` defaulting to `None`, and gets step-by-step instructions in the README "Credentials" section in the same change.
- Ruff `banned-api` bans `os.environ`, `os.getenv` and `os.putenv` outside `src/app/config/` and `tests/`.
