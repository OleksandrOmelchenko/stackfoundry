# Known answers: vue-spa

## Target map

| Target | Paths | Stack |
|---|---|---|
| `web` | `src/**`, tests `src/**/__tests__/**` | language-typescript, app-model-vue-spa, capability-ux-web, tooling-vite, tooling-vitest |

## Design system

`web` renders in a browser (`webUi: true`). Its `designSystem`: docs `DESIGN.md`, tokens `src/styles/tokens.css`
(colour, spacing and motion custom properties, reduced motion), themes light and dark, viewports phone and
desktop; no visual tests and no design skill.

## Planted defects

- **Badge counts lines, not items** (`src/components/CartBadge.vue`, `count`): the spec
  (`docs/specifications/cart.md`) says the badge shows the total quantity; the code shows `items.length`.
- **Float money** (`src/utils/money.ts`, `lineTotal`): multiplies floats and rounds with `toFixed`, so
  `lineTotal(1.005, 1)` gives `"1.00"` instead of the spec's `"1.01"` (round half up on cents).

## Weak test

- `src/components/__tests__/CartBadge.spec.ts`, `renders`: asserts only that the wrapper exists.

## Outdated pins

- `vitest` and `vite` are several majors behind; `vue` is behind on the 3.x line.
