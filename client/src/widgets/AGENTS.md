# widgets layer

Self-contained UI blocks that combine entities and features, such as a list together with its item actions.

- May import features, entities, and shared. May not import other widgets, pages, `app`, or the router.
- Handle loading, error, and empty states for the data they show (`Spinner`, `ErrorState`).
- Read data through entity query options and ports (`useQuery(<entity>Queries.list(use<Entity>Repository()))`), never through HTTP.
