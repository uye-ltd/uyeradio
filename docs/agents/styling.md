# Styling

How to write styles and visual components in `client/`. What they should look like is in the [Design system](design-system.md).

## Tokens

- Take colors, outlines, spacing, type, layers, and shadows from tokens. Stylelint rejects raw values.
- Name a token by its role, not its value. Add one when a role is new.
- Values are the original's. Do not round `0.55vh` or `1.5625rem` to a tidier step.
- Widths, heights, and offsets may be written in place: they are the layout itself, mostly in `vh` and `vw`.

## CSS Modules

- One module per component, next to it, with camelCase class names.
- A class styles its own element. Do not reach into a child component; give that component a prop.
- Show variants and states through attributes (`data-variant`, `data-width`, `data-active`, `data-color`, `aria-*`, `:checked`), not through joined class names.
- No `className` or `style` props in `shared/ui`; the production CSP also rejects `style` attributes in markup.
- Keys carry their own side margin, as the original spacing depends on it.
- Negative `z-index` places the back covers behind the page: do not give `Stage` or a column wrapper a `z-index`, `transform`, `filter`, or `opacity`.

## Components

- Look in `shared/ui` first. Extend a component with a prop before copying it.
- Components take data and callbacks as props. Sample data lives in `tests/`, never in `src/`.
- Lower layers link with `AppLink`; `app` connects it to the router.
- Put `data-part` on an element the design comparison measures, and keep the name when moving it.

## Accessibility

- Use real buttons, links, inputs, and labels. Every icon-only or unlabelled control has an accessible name.
- A picture that carries no information has `alt=""`.
- Keep the focus outline. Text hidden from sight but not from a screen reader uses the visually hidden class of its module.

## Checklist

1. `pnpm check`, then `pnpm test:e2e` (runs axe) and `pnpm test:design`.
2. Look at the change at 1440×900 and 2560×1440.
3. A new role, component, or intended difference is described in the [Design system](design-system.md).
