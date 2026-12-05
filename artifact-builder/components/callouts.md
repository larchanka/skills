# Callouts, badges, and status

Use callouts to draw attention to information that changes how the reader should interpret the page.

## Callout variants

```html
<aside class="callout callout-neutral">
  <strong>Summary</strong>
  <p>Context or a concise takeaway.</p>
</aside>

<aside class="callout callout-info">
  <strong>Implementation note</strong>
  <p>A useful technical detail.</p>
</aside>

<aside class="callout callout-warning">
  <strong>Assumption</strong>
  <p>A limitation or condition that may affect the conclusion.</p>
</aside>

<aside class="callout callout-danger">
  <strong>Important risk</strong>
  <p>A high-impact issue that needs attention.</p>
</aside>
```

Use one callout variant according to meaning, not decoration. Do not place every paragraph in a callout.

## Badges

```html
<span class="badge">Draft</span>
<span class="badge badge-success">Healthy</span>
<span class="badge badge-warning">Degraded</span>
<span class="badge badge-danger">Failed</span>
```

Badges are for short statuses or categories. Avoid using them for long sentences, headings, or ordinary metadata.

## Quotes

```html
<blockquote class="quote">
  <p>“A short quotation that supports the point being made.”</p>
  <cite>— Source or speaker</cite>
</blockquote>
```

Attribute quotations accurately. Do not fabricate sources or quotes.
