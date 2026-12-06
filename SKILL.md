---
name: paper-to-zh-html
description: >-
  Convert academic PDFs into offline, interactive HTML reading editions in Chinese or another requested language. Use for paper translation or reading editions that need embedded figures, source locators, tables and appendices.
---

# PDF Paper -> Offline Interactive HTML Reading Edition (`zh-CN` default / Any Language)

Turn an academic PDF paper into a single-file, offline-safe (`data:image/...;base64` only, strict Content-Security-Policy) interactive HTML reading edition—either translated into **Chinese (`zh-CN`, default)**, **any other target language** (`en`, `ja`, `ko`, `fr`, `de`, `es`, `pt`, `ru`, `ar`, ...), or reconstructed in **English (`target_lang="en"`)** as a single-column study edition featuring:

- Full faithful prose/translation across Title, Abstract, Sections, Limitations, References, and Appendices (zero silent omissions of footnotes, citations, metrics, or edge cases).
- Plain-language reading aids (`.note`, `.fig-glossary`) tailored for senior undergraduates and newcomers, clearly separated from original author claims.
- Visually audited figure crops embedded natively alongside crisp micro-icons and visual highlights (`bold`, `underline`, yellow highlights, muted zeros, `▲`/`▼` indicators).
- Structured collapsible `.prompt-card` blocks for Appendix prompts/cases and auto-linked bibliography lists.

## Multi-Language & Backward-Compatibility Support

- **Default (`zh-CN`)**: All existing calls to `html_theme.py` (`render_document`, `build_references_html`, `prompt_card_html`) and `build_html_from_json` continue producing Simplified Chinese UI chrome by default (`paper-to-zh-html` backwards-compatible).
- **Any Target Language**: Pass `target_lang` (e.g., `"en"`, `"ja"`, `"ko"`, `"zh-TW"`, `"fr"`, `"de"`, `"es"`, `"pt"`, `"ru"`, `"ar"`) in `build_html_from_json` arguments/spec or `html_theme.py` helper functions. Built-in presets localize all UI chrome (`<html lang>`, `dir="rtl"` for RTL languages like Arabic, TOC/theme/expand buttons, reference links, and section headings); any unlisted BCP-47 language falls back cleanly to neutral English chrome and accepts custom `ui_labels` overrides.

## Dual Execution Modes (Cross-Harness Compatible)

Every stage below works identically via **either**:

1. **Direct CLI Scripts** (any harness with shell access), or
2. **MCP Tools** (`scripts/mcp_server.py`, compatible with Claude Code, Codex CLI, Cursor, Gemini CLI, Antigravity, VS Code, or any stdio MCP host).

| Stage | CLI Command | Equivalent MCP Tool |
| :--- | :--- | :--- |
| 1. Inspect PDF & Text | `python3 scripts/inspect_pdf.py --pdf ... --out ...` | `inspect_pdf`, `read_pdf_text_slice` |
| 2. Styled Tables / Prompts / Refs | `python3 scripts/extract_tables_and_boxes.py {tables,prompts,refs} ...` | `extract_styled_tables`, `extract_prompt_boxes`, `extract_references` |
| 3. Crop Figures & Contact Sheets | `python3 scripts/crop_and_verify_assets.py {auto,manifest} ...` | `crop_figures_auto`, `crop_from_manifest` |
| 4. Assemble Offline HTML | `python scripts/build_html.py --spec ... --out ...` or a custom builder | `build_html_from_json` |
| 5. QA Validation Gate | `python3 scripts/audit_html.py --html ...` | `audit_html` |

## Prerequisites

Scripts require `pymupdf` and `pillow` (plus `node` optional for inline JavaScript syntax checks):

```bash
pip install -r ./requirements.txt
# or isolated without polluting system Python:
uvx --from git+https://github.com/xiaojian-fei/paper-to-zh-html paper-to-zh-html-mcp
```

## Five-Step Workflow

### Step 1: Structural & Text Extraction

Run `inspect_pdf` to dump full paged text (`text.txt`), outline metadata (`summary.json`), line-level Figure/Table/Box coordinates (`line_assets.json`), and preview page PNGs:

```bash
python3 ./scripts/inspect_pdf.py --pdf /path/to/paper.pdf --out /tmp/paper_work --dpi 180
```

Read the complete paper systematically in manageable slices (e.g., 100–200 lines at a time via file-read tools or `read_pdf_text_slice`) to map every section, footnote, equation, table, figure, and appendix before writing prose.

### Step 2: Tables, Prompt Boxes, and References Extraction

Raw `pdftotext` / `get_text()` drops table underlines, pastel highlight boxes, muted zero colors, vector delta triangles (`▲`/`▼`), and vector status badges (`✓`/`✗`/`⏱`). Run `extract_tables_and_boxes.py` (or the corresponding MCP tools) on pages containing styled tables, bordered prompt boxes, or bibliography entries:

```bash
# Styled table rows (B, U, HL, ~, ▲/▼, ✓/✗/⏱)
python3 ./scripts/extract_tables_and_boxes.py tables --pdf /path/to/paper.pdf --pages 4-12,21-27 --out /tmp/paper_work/tables_exact.txt

# Bordered Appendix prompt boxes (e.g. "Figure H." or "Box ")
python3 ./scripts/extract_tables_and_boxes.py prompts --pdf /path/to/paper.pdf --pages 84-95 --prefix "Figure H." --out /tmp/paper_work/prompts.json

# Hanging-indented 1-col or 2-col References with clickable PDF URIs
python3 ./scripts/extract_tables_and_boxes.py refs --pdf /path/to/paper.pdf --start-page 24 --end-page 34 --out /tmp/paper_work/refs.json
```

See [references/prompt-cards-and-refs.md](./references/prompt-cards-and-refs.md) for XML escaping and rendering rules.

### Step 3: Crop Figures & Visually Inspect Contact Sheets

Run heuristic multi-column figure cropping + verification contact sheet generation (`crop_figures_auto` or CLI):

```bash
python3 ./scripts/crop_and_verify_assets.py auto --pdf /path/to/paper.pdf --assets /tmp/paper_work/line_assets.json --out /tmp/paper_work/figs --dpi 220
```

Open and visually inspect **every** `_verify_sheet_*.png` using your harness's image/file viewer (or pass `include_contact_sheet_images=true` when calling the MCP tool on multimodal hosts). **Never skip visual verification:** check for clipped axis labels, cropped `(a)/(b)` subcaptions, or leaked body prose lines above figures. Adjust any imperfect boxes inside `figs/crop_manifest.json` (and add bespoke icon/sub-panel rects if needed), then re-run `crop_from_manifest`:

```bash
python3 ./scripts/crop_and_verify_assets.py manifest --pdf /path/to/paper.pdf --manifest /tmp/paper_work/figs/crop_manifest.json --out /tmp/paper_work/figs
```

Re-check the regenerated contact sheets until every crop is clean. Detailed cropping rules live in [references/layout-and-cropping.md](./references/layout-and-cropping.md).

### Step 4: Build Modular Bilingual / Multilingual HTML Edition

For standard structured builds, keep a portable JSON spec and per-section sources alongside the working assets. Record verified source page, object label and PDF version for each figure, table and equation. See [the build spec examples](./references/build-spec.md). Prepare the spec and invoke `build_html_from_json` (pass `"target_lang": "zh-CN"` / `"en"` / `"ja"` / ... and optional `"ui_labels"` overrides; figure/prompt fields accept neutral keys `caption`, `glossary`, `title_target`, `title_orig`, `title`, `summary` as well as legacy `*_zh`/`title_en` keys). For dense long papers (30+ tables, multi-panel showcases, complex custom layouts), copy [assets/example_build_skeleton.py](./assets/example_build_skeleton.py) and import helpers directly from [scripts/html_theme.py](./scripts/html_theme.py). Follow [references/pedagogy-and-translation.md](./references/pedagogy-and-translation.md).

Key engineering rules:

- Always embed figures inside `<div class="fig-frame">` with `#ffffff` background so dark-mode toggle never turns black ink invisible.
- Escape agent trace XML tags (`<thoughts>`, `<action>`, `<think>`, `<execution-feedback>`) via `html.escape()` inside `<pre class="orig-pre">`.
- Avoid unescaped double braces `{{` outside explicit JSON snippets and write literal dollar prices cleanly (e.g., `$14.99`, not `\$14.99`).
- Split massive papers (>40 pages) into modular Python builders (`part1_tables.py`, `part2_prompts.py`, `build_html.py`).

### Step 5: HTML Audit and Source Review

Run `audit_html` (CLI or MCP tool) against the finished HTML output:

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


After this structural audit, compare the edition to the original PDF independently. Review complete figure and table captions, numerical units and denominators, claim strength and the boundary between author statements and editorial notes. Log unresolved or unreviewed objects in the separate review report rather than presenting an audit PASS as translation certification. For full editions, match the source inventory of sections, figures, tables and appendices before reporting coverage.
