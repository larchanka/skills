# Diagrams and flows

Use diagrams to explain relationships, sequences, system boundaries, or decision paths that are difficult to understand in prose alone.

## Flow diagram

For simple flows, use semantic HTML and CSS:

```html
<div class="flow-diagram" aria-label="Request processing flow">
  <div class="flow-node">Incoming request</div>
  <div class="flow-connector" aria-hidden="true">↓</div>
  <div class="flow-node">Authentication</div>
  <div class="flow-connector" aria-hidden="true">↓</div>
  <div class="flow-node">Application service</div>
  <div class="flow-connector" aria-hidden="true">↓</div>
  <div class="flow-node">Database</div>
</div>
```

## Timeline

```html
<ol class="timeline">
  <li class="timeline-item">
    <time datetime="2026-01">January</time>
    <h3>Discovery</h3>
    <p>Interview users and document constraints.</p>
  </li>
  <li class="timeline-item">
    <time datetime="2026-02">February</time>
    <h3>Prototype</h3>
    <p>Validate the proposed workflow.</p>
  </li>
</ol>
```

## SVG diagrams

Use inline SVG when precise connections, grouping, or spatial layout matter. Add `<title>` and `<desc>` to make the diagram accessible. Keep labels in the SVG concise and ensure they remain legible at mobile sizes.

## Diagram rules

- Make direction and reading order obvious.
- Label relationships, not just nodes.
- Keep node text short; move explanations into nearby prose.
- Use consistent shapes for consistent meanings.
- Do not use color as the only distinction.
- Prefer a simple sequence or list over a diagram when the relationship is linear and obvious.
