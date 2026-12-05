# Typography components

Typography should make the content hierarchy obvious without relying on excessive size, weight, or color.

## Headings

Use semantic heading levels in order.

```html
<p class="eyebrow">ENGINEERING / REPORT</p>
<h1>Main artifact title</h1>
<p class="page-description">A concise explanation of the artifact.</p>

<section>
  <h2>Major section</h2>
  <h3>Supporting subsection</h3>
  <p>Body copy.</p>
</section>
```

Rules:
- One `h1` for the main artifact.
- Use `h2` for major sections and `h3` for subsections.
- Do not choose heading levels only for their visual size.
- Avoid long all-caps headings.

## Text styles

```html
<p class="muted">Secondary information</p>
<p class="footnote">A source note or qualification.</p>
<p><strong>Important:</strong> concise emphasis in a paragraph.</p>
```

Available classes:
- `.eyebrow` — small uppercase section label.
- `.muted` — secondary text.
- `.footnote` — compact explanatory or source note.
- `.page-description` — page-level introduction.
- `.report-subtitle` — report or article subtitle.
- `.report-meta` — date, author, reading time, and similar metadata.
- `.positive` / `.negative` — textual indication of direction or outcome.

Do not use color alone to convey positive or negative meaning. Include a word, symbol, or numeric context.
