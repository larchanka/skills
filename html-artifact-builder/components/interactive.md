# Interactive components

Interactions should make an artifact more useful, not merely more animated. Essential information must remain understandable if JavaScript does not run.

## Form controls

```html
<div class="field">
  <label for="region">Region</label>
  <select id="region">
    <option value="all">All regions</option>
    <option value="eu">Europe</option>
  </select>
</div>

<div class="field">
  <label for="query">Search</label>
  <input id="query" type="search" placeholder="Search records">
</div>
```

Use explicit labels. Do not rely on placeholder text as the only label.

## Buttons

```html
<button type="button" class="button button-primary">Apply</button>
<button type="button" class="button button-secondary">Reset</button>
```

Buttons must perform the action their labels promise. Use `type="button"` unless the control intentionally submits a form.

## Tabs

```html
<div class="tabs" data-tabs>
  <div class="tab-list" role="tablist" aria-label="Details">
    <button type="button" role="tab" aria-selected="true"
            aria-controls="panel-overview" id="tab-overview"
            data-tab="overview">Overview</button>
    <button type="button" role="tab" aria-selected="false"
            aria-controls="panel-details" id="tab-details"
            data-tab="details" tabindex="-1">Details</button>
  </div>
  <section role="tabpanel" id="panel-overview"
           aria-labelledby="tab-overview" data-panel="overview">
    Overview content.
  </section>
  <section role="tabpanel" id="panel-details"
           aria-labelledby="tab-details" data-panel="details" hidden>
    Detailed content.
  </section>
</div>
```

Tabs need working keyboard and pointer behavior. If no JavaScript behavior is implemented, use ordinary headings and sections instead.

## Accordions

```html
<details class="accordion">
  <summary>How is this calculated?</summary>
  <p>The value is calculated from the displayed inputs.</p>
</details>
```

Prefer native `<details>` when a custom accordion is not required.

## Interaction rules

- Use semantic controls and accessible labels.
- Show validation errors next to the relevant field.
- Provide a reset or undo path when users can make significant changes.
- Avoid surprising automatic changes.
- Keep the initial state useful.
- Avoid network requests and external dependencies.
- Keep data and calculations deterministic.
- Use `aria-live="polite"` for concise results that update dynamically.
