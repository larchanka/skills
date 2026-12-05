# HTML Artifact Builder Skill (`html-artifact-builder`)

An HTML-first artifact generation framework for AI agents. It creates polished, responsive, self-contained HTML documents such as dashboards, reports, comparisons, data explorers, diagrams, and presentations. The skill combines documented HTML components and design tokens with a lightweight CSS/JavaScript framework and dependency-free Python scripts that assemble, validate, and preview the final artifact.

The agent writes semantic HTML; the Python builder combines it with the shared shell and framework assets. The result is a standalone HTML file that can be opened locally or shared without a server or external libraries.

---

## Key Features

- **HTML-First Authoring**: The artifact's content and structure live in a body fragment (e.g. `artifact/body.html` in your project). HTML is the source of truth; JSON is optional and used only when structured data is useful across multiple elements.
- **Documented Component System**: Markdown references define the available layout, typography, metric, chart, table, callout, interaction, and diagram patterns. Agents should use these documented patterns rather than inventing a separate design system.
- **Consistent Design Tokens**: A shared token layer defines colors, typography, spacing, radii, shadows, and layout constraints across generated artifacts.
- **Standalone Output**: The builder inlines the HTML, CSS, JavaScript, and optional JSON data into one HTML file. No CDN, remote fonts, JavaScript libraries, CSS frameworks, or external runtime dependencies are required.
- **Responsive and Accessible by Default**: The framework includes mobile and print styles, reduced-motion support, semantic markup patterns, keyboard-friendly interactions, and guidance for accessible charts and diagrams.
- **Progressive Enhancement**: Essential information remains in the HTML if JavaScript is unavailable. Shared JavaScript enhances supported interactions without being the source of the document's core content.
- **Reusable Examples**: Reference fragments demonstrate dashboards, reports, comparisons, presentations, searchable data tables, and interactive tools.
- **Simple Build Pipeline**: Python scripts assemble the document, perform lightweight structural checks, and serve the output for local browser preview.

---

## Directory Structure

```text
html-artifact-builder/
├── SKILL.md                         # Agent instructions and end-to-end workflow
├── README.md                        # Human-readable documentation and quick start
├── components/
│   ├── tokens.md                    # Design tokens and visual foundations
│   ├── layout.md                    # Page containers, sections, cards, and grids
│   ├── typography.md                # Heading hierarchy and text styles
│   ├── metrics.md                   # KPI cards and progress indicators
│   ├── charts.md                    # SVG charts and chart accessibility
│   ├── tables.md                    # Semantic and responsive tables
│   ├── callouts.md                  # Callouts, badges, and quotes
│   ├── interactive.md               # Tabs, forms, accordions, and controls
│   └── diagrams.md                  # Flow diagrams, timelines, and SVG diagrams
├── templates/
│   ├── shell.html                   # Standalone HTML document shell
│   ├── header.html                  # Optional page-header markup pattern
│   ├── footer.html                  # Optional page-footer markup pattern
│   ├── css/
│   │   ├── tokens.css               # Design variables and foundations
│   │   ├── layout.css               # Base styles, layout, and typography
│   │   ├── components.css           # Cards, metrics, tables, forms, and callouts
│   │   ├── charts.css               # SVG charts, diagrams, and timelines
│   │   ├── interactive.css          # Tabs, forms, presentations, and tools
│   │   └── responsive.css           # Mobile, print, and reduced-motion styles
│   └── js/
│       ├── core.js                  # Shared formatting and accessibility helpers
│       ├── charts.js                # Optional chart enhancements
│       └── interactions.js          # Tabs, accordions, and presentation behavior
├── examples/
│   ├── dashboard.html               # KPI dashboard with charts and data table
│   ├── report.html                  # Structured report layout
│   ├── comparison.html              # Comparison cards and decision matrix
│   ├── presentation.html             # Navigable slide-style presentation
│   ├── data-explorer.html            # Searchable, filterable, sortable table
│   └── interactive-tool.html         # Interactive calculator example
├── scripts/
│   ├── build.py                     # Assemble a standalone HTML artifact
│   ├── validate.py                  # Lightweight HTML and dependency checks
│   └── preview.py                   # Local HTTP preview server
```

The skill directory contains only framework files. Artifact working files (`body.html`, optional `data.json`) and the generated standalone deliverable are created in a directory of your choice in your project, passed to the scripts as arguments. The optional `header.html` and `footer.html` files are markup references and are not automatically inserted by the builder.

---

## Prerequisites

1. **Python 3.9+**
2. **Modern browser**: Chrome, Firefox, Safari, or Edge for previewing the generated artifact.
3. **No Python packages required**: The build, validation, and preview scripts use only the Python standard library.

No Node.js installation, package manager, web server, or internet connection is required for building an artifact.

---

## Quick Start & CLI Usage

The commands below assume the skill lives at `SKILL_DIR` (the `html-artifact-builder/` directory) and your artifact working directory is `./artifact/`. Adjust paths to your project layout.

### 1. Create the HTML body fragment

Create `artifact/body.html`. It must contain the content inside the document body, not a complete HTML document. Do not include `<!doctype>`, `<html>`, `<head>`, or `<body>` tags.

```html
<header class="page-header">
  <p class="eyebrow">Engineering</p>
  <h1>Service Reliability Overview</h1>
  <p class="page-description">A concise view of availability and incident trends.</p>
</header>

<section class="section">
  <h2>Key metrics</h2>
  <!-- Use the documented component patterns from components/metrics.md. -->
</section>
```

Read `components/tokens.md`, `components/layout.md`, and `components/typography.md` first. Then read only the component references needed for the artifact. Use `examples/` for patterns when useful.

### 2. Build the standalone HTML file

```bash
python3 SKILL_DIR/scripts/build.py \
  --title "Service Reliability Overview" \
  --body ./artifact/body.html \
  --output ./artifact/service-reliability.html
```

The builder reads the given body fragment, the shared shell, all CSS files, and all shared JavaScript files. `--body` and `--output` are required; all paths can point anywhere in your project (or an absolute path the user requests).

Examples:

```bash
# Include optional structured JSON data
python3 SKILL_DIR/scripts/build.py \
  --title "Usage Explorer" \
  --body ./artifact/body.html \
  --data ./artifact/data.json \
  --output ./artifact/usage-explorer.html
```

When `--data` is supplied, the builder exposes the parsed JSON as `window.ARTIFACT_DATA` before the shared JavaScript executes. Do not put executable code or HTML in the JSON file.

### 3. Validate the generated document

```bash
python3 SKILL_DIR/scripts/validate.py ./artifact/service-reliability.html
```

The `html` argument is required. The validator checks document structure, tag nesting, duplicate IDs, unresolved template placeholders, required document metadata, and remote assets. Remote assets fail validation by default; `--allow-external` can be used when external references are intentional:

```bash
python3 SKILL_DIR/scripts/validate.py --allow-external ./artifact/report.html
```

This is a lightweight structural validator, not a complete HTML conformance checker or JavaScript runtime test.

### 4. Preview in a browser

```bash
python3 SKILL_DIR/scripts/preview.py --file ./artifact/service-reliability.html
```

The preview server binds to `127.0.0.1:8000` by default and opens the given file in a browser. `--file` is required. Use custom settings when needed:

```bash
python3 SKILL_DIR/scripts/preview.py --file ./artifact/report.html --port 8080 --no-browser
```

Stop the server with `Ctrl+C`.

### 5. Deliver the artifact

The primary deliverable is the HTML file passed as `--output` (e.g. `./artifact/service-reliability.html`). It is a standalone file containing the document markup, CSS, shared JavaScript, and optional data. Provide this file to the user rather than only sharing the body fragment.

---

## Authoring & Safety Rules

- **Keep framework files immutable during artifact creation**: Do not modify `templates/`, `components/`, or `scripts/` to satisfy a one-off request.
- **Use local assets only**: Prefer inline SVG, CSS, and embedded data. Do not add remote images, fonts, scripts, stylesheets, CDNs, or third-party libraries unless the user explicitly requires them and the trade-off is clear.
- **Preserve semantic content**: Use meaningful HTML elements, logical heading order, accessible labels, and text alternatives for visualizations.
- **Keep essential information visible without JavaScript**: Interactions should enhance the artifact, not hide its primary content behind client-side rendering.
- **Do not fabricate data**: Preserve source values and units. Mark assumptions, estimates, and derived calculations clearly.
- **Avoid unnecessary complexity**: Do not add charts, tables, interactions, or decorative elements unless they improve understanding or usability.
- **Do not edit generated output directly**: Make changes in the body fragment (e.g. `artifact/body.html`) or its `data.json`, then rebuild.

---

## Examples

The `examples/` directory contains complete body fragments that can be used as implementation references:

- **Dashboard**: KPI cards, SVG chart, distribution bars, and a data table.
- **Report**: Executive summary, sections, metrics, charts, and tables.
- **Comparison**: Recommendation, comparison cards, and decision matrix.
- **Presentation**: Slide-style layout with keyboard navigation.
- **Data Explorer**: Searchable, filterable, sortable data table.
- **Interactive Tool**: A working cloud-cost calculator.

These are body fragments, not complete HTML documents. Build them through the shared shell and framework. Some examples include small inline scripts to demonstrate artifact-specific behavior; keep such code minimal and ensure the content remains useful without it.

---

## Validation & Testing Notes

The project currently provides a structural validator and browser-preview workflow, but no automated unit-test suite. For each finished artifact, verify:

- The build completes and the `--output` HTML file is created.
- The validation script passes on that file.
- The artifact has no horizontal overflow at mobile widths.
- Charts, tables, and diagrams remain understandable on narrow screens.
- Interactive controls work with mouse and keyboard.
- There are no clipped elements, broken local references, or console errors.
- Essential information remains readable if JavaScript is disabled.
- The final document does not unexpectedly depend on network resources.

The preview step is a manual visual and interaction check; passing the structural validator alone does not guarantee visual correctness.
