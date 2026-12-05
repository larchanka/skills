# Design tokens

Tokens are centralized in `templates/css/tokens.css`. Use existing tokens before introducing new colors, spacing values, or radii.

## Color

| Token | Purpose |
|---|---|
| `--color-bg` | Page background |
| `--color-surface` | Cards and input surfaces |
| `--color-surface-muted` | Subtle secondary surface |
| `--color-text` | Primary text |
| `--color-text-muted` | Secondary text |
| `--color-border` | Borders and separators |
| `--color-primary` | Primary actions and data series |
| `--color-primary-soft` | Soft primary background |
| `--color-success` / `--color-success-soft` | Positive state |
| `--color-warning` / `--color-warning-soft` | Warning state |
| `--color-danger` / `--color-danger-soft` | Error or destructive state |
| `--color-info` / `--color-info-soft` | Informational state |

## Typography

- `--font-sans` — system sans-serif stack.
- `--font-mono` — system monospace stack.
- `--font-size-xs`, `--font-size-sm`, `--font-size-base`, `--font-size-lg`, `--font-size-xl`, `--font-size-2xl`, `--font-size-3xl`.
- `--line-height-tight`, `--line-height-normal`.

## Spacing

Use the spacing scale rather than arbitrary values:
`--space-1`, `--space-2`, `--space-3`, `--space-4`, `--space-5`, `--space-6`, `--space-8`, `--space-10`, `--space-12`.

## Shape and elevation

- `--radius-sm`, `--radius-md`, `--radius-lg`, `--radius-pill`.
- `--shadow-card`, `--shadow-raised`.

## Layout

- `--content-max` — standard artifact width (960px).
- `--content-wide` — wide layout width (1200px).
- `--focus-ring` — visible keyboard focus treatment.

## Rules

1. Do not introduce a new token for a one-off value.
2. Keep semantic colors consistent; do not use warning colors for decoration.
3. Do not encode meaning with color alone.
4. Inline styles are acceptable for dynamic values such as progress widths, but not for the global visual system.
5. When changing a token, consider all components that consume it.
6. Provide sensible fallback values in component CSS for browsers that do not support CSS custom properties.
