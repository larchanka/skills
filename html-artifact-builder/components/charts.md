# Charts and data visualization

Use a chart when a visual encoding reveals a pattern more clearly than prose or a table. Keep the underlying values and units available to the reader.

## Chart container

```html
<div class="card">
  <div class="card-header">
    <div>
      <h2>Requests over time</h2>
      <p class="muted">Daily requests · thousands</p>
    </div>
    <span class="badge">Last 30 days</span>
  </div>
  <div class="chart-container">
    <svg viewBox="0 0 640 240" role="img"
         aria-labelledby="chart-title chart-desc"
         class="chart-svg">
      <title id="chart-title">Daily requests</title>
      <desc id="chart-desc">Requests trend upward over the displayed period.</desc>
      <!-- chart grid, labels, and data marks -->
    </svg>
  </div>
</div>
```

## SVG chart primitives

Use inline SVG for charts to avoid external charting dependencies.

Suggested classes:
- `.chart-container` — responsive chart viewport.
- `.chart-svg` — SVG sizing and typography.
- `.chart-grid` — axis grid lines.
- `.chart-labels` — axis and tick labels.
- `.chart-line` — line series.
- `.chart-area` — area under a line.
- `.chart-bar` — bar marks.
- `.chart-point` — point markers.
- `.chart-legend` — series key.

Example line and area:

```html
<svg viewBox="0 0 600 220" role="img"
     aria-labelledby="t d" class="chart-svg">
  <title id="t">Weekly active users</title>
  <desc id="d">Values increase from 120 to 190 thousand.</desc>
  <g class="chart-grid">
    <line x1="40" y1="30" x2="580" y2="30"/>
    <line x1="40" y1="90" x2="580" y2="90"/>
    <line x1="40" y1="150" x2="580" y2="150"/>
  </g>
  <path class="chart-area" d="M40 145 L150 120 L260 130 L370 80 L480 65 L580 40 L580 180 L40 180 Z"/>
  <path class="chart-line" d="M40 145 L150 120 L260 130 L370 80 L480 65 L580 40"/>
</svg>
```

## Chart rules

- Include a title, units, and a short accessible description.
- Label axes when the scale is not self-evident.
- Use consistent scales when comparing series.
- Do not truncate axes in a way that exaggerates differences without making that choice explicit.
- Avoid 3D effects and decorative chart junk.
- Use patterns, labels, or line styles in addition to color.
- For small datasets, a table may be clearer than a chart.
- Do not invent missing observations or interpolate silently.

## Responsive behavior

Use a stable `viewBox`; let `.chart-svg` scale to the available width. Keep labels large enough to read on mobile. If a chart needs many labels, reduce tick frequency rather than shrinking all text.
