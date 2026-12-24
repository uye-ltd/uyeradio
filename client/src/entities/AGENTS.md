# entities layer

Business entities: domain types, a repository port, its adapters, query options, and presentational UI.

- `model/`: domain types and errors, the `<Entity>Repository` port, its context provider and hook, and query keys and options.
- `api/`: the HTTP adapter (`createHttp<Entity>Repository(client)`). It is the only code that calls the generated SDK. It maps API errors to domain errors and DTOs to domain types.
- `ui/`: presentational components without side effects. Actions come in through props (slots).
- Tests: an in-memory fake and a `describe<Entity>RepositoryContract()` suite live in `tests/support/<entity>.ts`. Run the contract against the fake and against the HTTP adapter with MSW.
- May import only shared, and other entities only through `@x`: `entities/<provider>/@x/<consumer>.ts` exports what the consumer needs, and the consumer imports `@/entities/<provider>/@x/<consumer>`. Use it only when composing in a higher layer does not work.
