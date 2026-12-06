---
name: html-artifact-builder
description: Create polished, responsive, standalone HTML artifacts such as dashboards, reports, presentations, data visualizations, comparisons, and interactive tools. Use when the user asks to build or generate a visual artifact that should run in a browser or be delivered as a self-contained HTML file.
metadata:
   version: 1.0.0
---

# HTML Artifact Builder

Create self-contained HTML artifacts using this skill's built-in HTML, CSS, and JavaScript components.

The output must be a single standalone HTML file that works locally in a browser with no external dependencies, CDNs, servers, build tools, or network access.

## Workflow

1. Understand the user's goal and pick the closest artifact type from `examples/`.
2. Choose a working directory in the user's project (for example, `<project>/artifact/`). Never write working or output files into this skill's directory, and never modify `templates/` unless explicitly asked.
3. Read only the relevant docs from `components/` and inspect the closest reference in `examples/`.
4. Compose `<project>/artifact/body.html` as a **body fragment only** — do not include `<!doctype>`, `<html>`, `<head>`, `<body>`, or an outer `<main class="artifact">` wrapper (`templates/shell.html` provides them), and do not duplicate framework CSS or JS.
5. Add `<project>/artifact/data.json` only when separating structured data from markup provides a clear benefit.
6. Build the final standalone HTML file:

   ```bash
   python3 <skill-dir>/scripts/build.py \
     --body <project>/artifact/body.html \
     --output <project>/artifact/report.html \
     --title "Report title"
   ```

   Add `--data <project>/artifact/data.json` when using a data file. Use the user's requested path as `--output` if they specified one.

7. Validate the generated artifact:

   ```bash
   python3 <skill-dir>/scripts/validate.py <project>/artifact/report.html
   ```

8. Fix any validation errors and rebuild before delivering. If the user wants to preview locally, run `python3 <skill-dir>/scripts/preview.py --file <project>/artifact/report.html`.

## Available documentation

Read only what is relevant to the current task:

- `components/tokens.md` — design tokens, colors, spacing, typography scales
- `components/layout.md` — page layouts, grids, sections, containers
- `components/typography.md` — headings, text, labels, emphasis
- `components/metrics.md` — KPI cards, statistics, progress indicators
- `components/charts.md` — charts and data visualization
- `components/tables.md` — tables and tabular data
- `components/callouts.md` — alerts, notes, highlights, quotes
- `components/interactive.md` — tabs, accordions, controls, interactive elements
- `components/diagrams.md` — diagrams, flows, timelines, relationships

## Reference examples

Inspect the example closest to the requested output in `examples/` and adapt its patterns rather than copying irrelevant sections:

| File | Purpose |
|---|---|
| `dashboard.html` | KPI dashboards, analytics, monitoring |
| `report.html` | Long-form reports, research, technical analysis |
| `comparison.html` | Product, technology, and option comparisons |
| `presentation.html` | Browser-based slide presentations |
| `data-explorer.html` | Searchable, filterable data exploration |
| `interactive-tool.html` | Calculators, configurators, and small applications |

## Built-in framework hooks

The build script inlines `templates/css/` and `templates/js/` automatically:

- **Data**: `--data` is exposed as `window.ARTIFACT_DATA` (and `window.Artifact.data`).
- **Helpers**: `window.Artifact` (`formatNumber`, `formatCompact`, `formatPercent`, `announce`, `root`) and `window.ArtifactCharts` (`updateBarChart`).
- **Declarative interactions**: `data-tabs` (`role="tab"` / `role="tabpanel"`), `data-accordion-trigger` (`aria-controls`), and `data-presentation` (`data-presentation-slide`, `data-prev`, `data-next`, `data-slide`, `data-slide-counter`, `data-progress`). Use these instead of writing duplicate inline scripts.

## Implementation rules

- **HTML**: Use semantic elements and documented components; fall back to custom HTML/inline SVG only when existing components cannot represent the content. Keep all essential information in the HTML so it remains readable without JavaScript.
- **CSS**: Use existing design tokens and utilities. Design mobile-first with a fluid layout (`width: 100%`, max content width ~`960px` unless the artifact needs wider). Avoid decorative effects that compete with content.
- **JavaScript**: Use vanilla JS only for interactions and visualizations, never for rendering essential content. Feature-detect browser APIs and keep interactions working offline.
- **Charts & diagrams**: Prefer documented chart components or inline SVG. Include clear labels, values, units, and legends; never rely on color alone; ensure visuals resize with their container.
- **Content**: Preserve the user's facts, numbers, and terminology. Do not invent missing data, sources, or conclusions; clearly label estimates or assumptions; leave no placeholders or unfinished sections.

## Project structure

```text
html-artifact-builder/
├── SKILL.md
├── templates/       # Framework shell, CSS, and JavaScript
├── components/      # Agent-facing component documentation
├── examples/        # Reference body fragments
└── scripts/         # build.py, validate.py, preview.py
```

## Final delivery

Deliver the generated `--output` HTML file to the user. Briefly describe what was created and any relevant limitations without dumping implementation details unless requested.
