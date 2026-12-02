---
name: paper-to-zh-html
description: >-
  Convert an academic PDF paper (single- or multi-column, short or 100-page long)
  into a self-contained, offline, undergraduate-friendly Chinese HTML reading
  edition with accurately cropped embedded figures, styled data tables,
  collapsible original prompt boxes, hyperlinked references, and strict CSP
  verification. Use when the user asks to dissect, translate, or build an offline
  bilingual/Chinese HTML reading edition of a PDF paper.
---

# PDF Paper -> Offline Chinese HTML Reading Edition

Turn any academic PDF paper into a single-file, offline-safe (`data:image/...;base64` only, strict Content-Security-Policy) Chinese HTML reading edition featuring:

- Full faithful translation across Title, Abstract, Sections, Limitations, References, and Appendices (zero silent omissions of footnotes, citations, metrics, or edge cases).
- Plain-Mandarin reading aids (`.note`, `.fig-glossary`) tailored for senior undergraduates, clearly separated from original author claims.
- Visually audited figure crops embedded natively alongside crisp micro-icons and visual highlights (`bold`, `underline`, yellow highlights, muted zeros, `▲`/`▼` indicators).
- Structured collapsible `.prompt-card` blocks for Appendix prompts/cases and auto-linked bibliography lists.

## Prerequisites

Scripts require `pymupdf` and `pillow` (plus `node` optional for inline JavaScript syntax checks):

```bash
pip install -r ./requirements.txt
# or without polluting system Python:
uv run --with pymupdf --with pillow python3 <script.py> ...
```

## Five-Step Workflow

### Step 1: Structural & Text Extraction

Run [inspect_pdf.py](./scripts/inspect_pdf.py) to dump full paged text (`text.txt`), outline metadata (`summary.json`), line-level Figure/Table/Box coordinates (`line_assets.json`), and preview page PNGs:

```bash
python3 ./scripts/inspect_pdf.py --pdf /path/to/paper.pdf --out /tmp/paper_work --dpi 180
```

Read the complete paper systematically (e.g., `100`-line slices of `text.txt` in parallel batches) to map every section, footnote, equation, table, figure, and appendix before writing prose.

### Step 2: Tables, Prompt Boxes, and References Extraction

Raw `get_text()` drops table underlines, pastel highlight boxes, muted zero colors, vector delta triangles (`▲`/`▼`), and vector status badges (`✓`/`✗`/`⏱`). Use [extract_tables_and_boxes.py](./scripts/extract_tables_and_boxes.py) on pages that contain styled tables, prompt boxes, or bibliography pages:

```bash
# Extract styled table rows (B, U, HL, ~, ▲/▼, ✓/✗/⏱)
python3 ./scripts/extract_tables_and_boxes.py tables --pdf /path/to/paper.pdf --pages 4-12,21-27 --out /tmp/paper_work/tables_exact.txt

# Extract bordered Appendix prompt boxes (e.g. "Figure H." or "Box ")
python3 ./scripts/extract_tables_and_boxes.py prompts --pdf /path/to/paper.pdf --pages 84-95 --prefix "Figure H." --out /tmp/paper_work/prompts.json

# Extract hanging-indented References with clickable PDF URIs
python3 ./scripts/extract_tables_and_boxes.py refs --pdf /path/to/paper.pdf --start-page 24 --end-page 34 --out /tmp/paper_work/refs.json
```

See [references/prompt-cards-and-refs.md](./references/prompt-cards-and-refs.md) for escaping and rendering rules.

### Step 3: Crop Figures & Inspect Contact Sheets

Run heuristic multi-column figure cropping + verification contact sheet generation with [crop_and_verify_assets.py](./scripts/crop_and_verify_assets.py):

```bash
python3 ./scripts/crop_and_verify_assets.py auto --pdf /path/to/paper.pdf --assets /tmp/paper_work/line_assets.json --out /tmp/paper_work/figs --dpi 220
```

Inspect every `_verify_sheet_*.png` visually using `read_file`. **Never skip visual verification:** check for clipped axis labels, cropped `(a)/(b)` subcaptions, or leaked body prose lines above figures. Adjust any imperfect boxes inside `figs/crop_manifest.json` (and add bespoke icon/sub-panel rects if needed), then re-run:

```bash
python3 ./scripts/crop_and_verify_assets.py manifest --pdf /path/to/paper.pdf --manifest /tmp/paper_work/figs/crop_manifest.json --out /tmp/paper_work/figs
```

Re-check the regenerated contact sheets until every crop is clean. Detailed cropping rules live in [references/layout-and-cropping.md](./references/layout-and-cropping.md).

### Step 4: Build Modular Bilingual HTML Generator

Copy [assets/example_build_skeleton.py](./assets/example_build_skeleton.py) as your starter script, importing shared components from [html_theme.py](./scripts/html_theme.py). Keep translation complete and faithful, and add plain-Mandarin explanation boxes following [references/pedagogy-and-translation.md](./references/pedagogy-and-translation.md).

Key engineering rules:

- Always embed figures inside `<div class="fig-frame">` with `#ffffff` background so dark-mode toggle never turns black ink invisible.
- Escape agent trace XML tags (`<thoughts>`, `<action>`, `<think>`, `<execution-feedback>`) via `html.escape()` inside `<pre class="orig-pre">`.
- Avoid unescaped double braces `{{` outside explicit JSON snippets and write literal dollar prices cleanly (e.g., `$14.99`, not `\$14.99`).
- Split massive papers (>40 pages) into three clean Python modules (`part1_tables.py`, `part2_prompts.py`, `build_html.py`) before generating the final HTML.

### Step 5: Automated QA Validation

Run [audit_html.py](./scripts/audit_html.py) against the finished HTML output:

```bash
python3 ./scripts/audit_html.py --html /path/to/OUTPUT_ZH.html --expect-tables <N> --expect-toggles <K> --expect-refs <R>
```

Verify output prints `RESULT: PASS` with:

- `CSP_PRESENT=True`
- `DUPLICATES=[]`, `BROKEN_ANCHORS=[]`
- `EXT_BAD=[]`, `BAD_IMGS=[]`
- `BAD_GRID_TABLES=[]` (strict rectangular `colspan`×`rowspan` coverage check)
- `STRAY_XML=[]`, `DOUBLE_BRACES=0`, `BACKSLASH_DOLLARS=0`
- `JS_FAILURES=[]`
