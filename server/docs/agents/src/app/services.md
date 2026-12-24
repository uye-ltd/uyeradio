# Services

- `src/app/services/` holds use cases, transport-independent types, errors, and ports (`Protocol` interfaces). It never imports FastAPI, settings, or database drivers; import-linter enforces it.
- Express a port in service terms, beside the use case that needs it, without driver types.
- Expected failures raise a `ServiceError` subclass (`NotFoundError`, `ConflictError` in `services/errors.py`); define feature-specific subclasses next to the feature. Add a new error kind to the [error handlers](api.md) and to the architecture docs.
- A use case decides which operations form one transaction: it enters the `UnitOfWork` port (`services/unit_of_work.py`) and calls `commit()`; leaving without a commit discards the work. Do not commit inside individual repository methods.
- Test use cases with in-memory fakes, without FastAPI or a database.
