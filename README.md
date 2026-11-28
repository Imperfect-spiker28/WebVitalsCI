# WebVitalsCI

Zero-dependency static bundle budget and web performance regression checker for CI/CD.

## Features

- **Bundle & asset budget enforcement** — Measures raw and gzipped sizes for JS, CSS, images, fonts, and HTML across your build output (`dist/`, `build/`, `out/`).
- **HTML performance lints** — Flags render-blocking `<script>` tags missing `defer`/`async`/`type="module"`, `<img>` tags missing explicit `width`/`height` (CLS risk), and oversized inline assets.
- **Configurable JSON budgets** — Define `max_js_kb`, `max_css_kb`, `max_total_kb`, and `max_asset_kb` in a `vitals.budget.json` file.
- **CI-ready output** — Supports `--json`, `--markdown` PR summaries, and `--fail-on-budget` exit codes.

## Installation

```bash
pip install -e .
```

## Usage

```bash
# Audit a built frontend directory
webvitalsci audit dist/

# Enforce custom budgets and emit a Markdown PR table
webvitalsci audit dist/ --budget examples/vitals.budget.json --fail-on-budget --markdown
```

## CI Integration

A ready-to-use GitHub Actions workflow is included in [`docs/ci.yml`](docs/ci.yml).
