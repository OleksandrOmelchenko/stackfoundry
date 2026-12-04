# Shop front-end design

Colours, spacing and motion come from `src/styles/tokens.css`; components never use raw values.

## Themes

Light and dark. The dark theme sets `data-theme="dark"` on the root element and redefines the colour tokens.

## Viewports

Phones and desktop browsers; every screen works from a 360px-wide phone up.

## Interaction

Every control shows hover, keyboard focus, pressed and disabled states. Anything that loads data shows a loading,
an empty and an error state.

## Motion

Use `--motion-duration-short` for hover and press feedback and `--motion-duration-medium` for panels. When the user
asks for reduced motion, transitions drop to an instant change.
