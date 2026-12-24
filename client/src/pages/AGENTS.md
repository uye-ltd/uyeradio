# pages layer

One slice per route screen (`pages/<name>/ui/<name>-page.tsx`, exported from `index.ts`).

- Compose widgets and features. Keep pages free of data fetching and business rules.
- Pages may use the router (`Link`, params, search params). Lower layers receive routing data as props.
- May import widgets, features, entities, and shared. May not import other pages or `app`.
- Register the page in `app/router/router.tsx` with a `head` title, and a loader that prefetches its data when it has any.
