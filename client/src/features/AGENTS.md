# features layer

User interactions that change something: forms, mutations, toggles. Name slices `<verb>-<noun>`.

- `model/`: validation schemas (Zod), mutation hooks (`useMutation` against the entity port, invalidating the entity's query keys), and Zustand stores for client-only state.
- `ui/`: components that use the model. Forms use TanStack Form with the Zod schema as validator and `shared/ui` fields.
- May import entities and shared. May not import other features, widgets, pages, `app`, or the router.
- Handle expected domain errors (`<Entity>NotFoundError`) in the mutation. Show failures to the user with `getErrorMessage()`: an inline alert. The query client logs them.
