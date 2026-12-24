# pages layer

One slice per route screen (`pages/<name>/ui/<name>-page.tsx`, exported from `index.ts`).

- Compose widgets and features. Keep pages free of data fetching and business rules.
- Link with `AppLink`. Route params reach a page as props from `app/router`; lower layers receive routing data the same way.
- May import widgets, features, entities, and shared. May not import other pages or `app`.
- Register the page in `app/router/router.tsx` with a `head` title, and a loader that prefetches its data when it has any.
