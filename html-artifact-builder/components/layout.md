# Layout components

Use layout primitives to establish page structure before adding content components. Prefer a small number of clear regions over deeply nested containers.

## Page container

Use `.artifact-page` as the root of an artifact body.

```html
<div class="artifact-page">
  <header class="page-header">
    <div>
      <p class="eyebrow">SECTION / CONTEXT</p>
      <h1>Page title</h1>
      <p class="page-description">A short explanation of what this page contains.</p>
    </div>
    <span class="badge">Optional status</span>
  </header>

  <section class="card">
    <h2>Section title</h2>
    <p>Section content.</p>
  </section>
</div>
```

## Page header

Classes:
- `.page-header` — title area with optional actions or status.
- `.eyebrow` — small uppercase context label.
- `.page-description` — supporting sentence under the title.
- `.header-actions` — optional group of metadata or actions.

Guidelines:
- Use one primary `h1` per artifact.
- Keep the description to one or two short sentences.
- Do not put every piece of metadata in a badge.

## Cards and sections

```html
<section class="card">
  <div class="card-header">
    <div>
      <h2>Section title</h2>
      <p class="muted">Optional context</p>
    </div>
    <span class="badge">Last 30 days</span>
  </div>
  <p>Content goes here.</p>
</section>
```

Use `.card` to group content that belongs together. Avoid putting a card inside another card unless the inner group has a clear independent purpose.

## Grids

```html
<div class="metric-grid">
  <article class="card">...</article>
  <article class="card">...</article>
  <article class="card">...</article>
</div>

<div class="section-grid section-grid-wide">
  <section class="card">...</section>
  <section class="card">...</section>
</div>
```

- `.metric-grid` — equal-width KPI cards.
- `.metric-grid-compact` — tighter KPI arrangement.
- `.section-grid` — two-column content layout.
- `.section-grid-wide` — weighted two-column layout.
- `.tool-grid` — input and result panels.
- `.comparison-grid` — comparison columns.

The CSS falls back to wrapping flex layouts where grid is unavailable. At narrow widths, columns stack.

## Spacing utilities

- `.stack` — vertical flow.
- `.cluster` — wrapping horizontal group.
- `.muted` — secondary text.
- `.footnote` — small supporting note.

Prefer component spacing over arbitrary inline margins. Use inline styles only for data-driven dimensions such as progress widths.
