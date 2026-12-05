# Metrics and KPI components

Use metric cards when a small number of important values should be understood at a glance.

## Metric card

```html
<article class="card metric-card">
  <p class="metric-label">Monthly active users</p>
  <p class="metric-value">128,400</p>
  <p class="metric-change positive">
    ↑ 8.4% <span class="muted">vs previous month</span>
  </p>
</article>
```

Classes:
- `.metric-grid` — group of metric cards.
- `.metric-grid-compact` — smaller metric grid.
- `.metric-card` — card content.
- `.metric-label` — name of the measure.
- `.metric-value` — prominent value.
- `.metric-change` — change or comparison.
- `.positive` / `.negative` — directional text styling.

## Progress indicator

```html
<div class="distribution-item">
  <div class="distribution-label">
    <span>Completed</span>
    <strong>72%</strong>
  </div>
  <div class="progress-track" role="progressbar"
       aria-label="Completed" aria-valuemin="0"
       aria-valuemax="100" aria-valuenow="72">
    <span class="progress-fill" style="width:72%"></span>
  </div>
</div>
```

Use progress bars for bounded values such as completion, utilization, or share of a whole. Always show the numeric value in text.

## Bar comparison

```html
<div class="bar-comparison">
  <div class="bar-row">
    <span>Previous</span>
    <div class="bar-track"><span class="bar-fill" style="width:80%"></span></div>
    <strong>80</strong>
  </div>
  <div class="bar-row">
    <span>Current</span>
    <div class="bar-track"><span class="bar-fill" style="width:100%"></span></div>
    <strong>100</strong>
  </div>
</div>
```

Normalize bar widths against a stated maximum or common baseline. Do not compare unrelated units on the same scale.
