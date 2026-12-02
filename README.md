# paper-to-zh-html

> **Turn dense academic PDF papers into self-contained, offline, undergraduate-friendly Chinese HTML reading editions.**  
> **将学术论文 PDF 拆解、精译并重构为自包含离线交互式中文精读 HTML 的全流程 Antigravity Skill 与工具链。**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](#requirements)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## Why This Skill Exists

Reading 30–100+ page multi-agent / LLM benchmark PDFs in raw two-column layout often hurts comprehension due to page jumping, unlinked citations, dense English tables without annotations, and raw multi-page system prompt appendices.

This skill encodes a battle-tested **5-stage engineering + pedagogical workflow** (validated on 27-page and 95-page benchmark papers):

1. **Inspect & Extract (`inspect_pdf.py`)**: Dump paged text, outline ToC, URL links, line-level Figure/Table/Box captions + single/two-column geometry, and page PNG previews.
2. **Rich PDF Element Recovery (`extract_tables_and_boxes.py`)**: Extract PDF vector styles that plain `pdftotext` loses—table underlines (`U`), pastel/yellow highlights (`HL`), muted zeros (`~`), delta arrows (`▲`/`▼`), outcome badges (`✓`/`✗`/`⏱`), bordered `tcolorbox` prompt templates, and hanging-indented hyperlinked references.
3. **Crop & Contact-Sheet Visual QA (`crop_and_verify_assets.py`)**: Automatically crop multi-column or full-width figures above captions (without body-prose bleed), or crop exact rectangles from a `crop_manifest.json`, tiling all outputs into `_verify_sheet_*.png` contact sheets for fast visual sign-off.
4. **Build Offline HTML (`html_theme.py`)**: Shared light/dark/print-CSS theme, sticky collapsible sidebar TOC, global prompt-toggle (`#toggle-orig`), base64-only `<img>` embedding inside white-backed `.fig-frame` cards, strict CSP (`default-src 'none'; ... img-src data:`), and beginner-friendly `.note` / `.fig-glossary` teaching boxes.
5. **Automated Audit (`audit_html.py`)**: Verify strict CSP, zero duplicate IDs, zero broken `#anchor` links, zero external image links, PIL verification of every unique base64 PNG, strict `colspan`×`rowspan` rectangular check on every `<table>`, zero stray unescaped `<thought>`/`<action>` XML tags, and inline JavaScript syntax check (`node --check`).

## Quick Start

### Install as an Antigravity Skill

Clone or symlink directly into your Antigravity global or workspace skills folder:

```bash
# Machine-local global discovery:
git clone https://github.com/xiaojian-fei/paper-to-zh-html.git ~/.gemini/config/skills/paper-to-zh-html

# Or project workspace sharing:
git clone https://github.com/xiaojian-fei/paper-to-zh-html.git <your-project>/.agents/skills/paper-to-zh-html
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Run CLI Pipeline Manually

```bash
# 1. Inspect PDF structure & text
python3 scripts/inspect_pdf.py --pdf paper.pdf --out work/ --dpi 180

# 2. Extract tables (styles/arrows/highlights), Appendix prompts, and References
python3 scripts/extract_tables_and_boxes.py tables --pdf paper.pdf --pages 5-12 --out work/tables_exact.txt
python3 scripts/extract_tables_and_boxes.py prompts --pdf paper.pdf --pages 20-27 --prefix "Figure " --out work/prompts.json
python3 scripts/extract_tables_and_boxes.py refs --pdf paper.pdf --start-page 11 --end-page 14 --out work/refs.json

# 3. Auto-crop figures & generate contact sheets
python3 scripts/crop_and_verify_assets.py auto --pdf paper.pdf --assets work/line_assets.json --out work/figs/

# 4. Build HTML using scripts/html_theme.py & assets/example_build_skeleton.py, then audit:
python3 scripts/audit_html.py --html PAPER_ZH.html
```

## Directory Layout

```text
paper-to-zh-html/
├── SKILL.md                          # Antigravity agent skill instructions & workflow
├── README.md                         # Project documentation
├── requirements.txt                  # pymupdf, pillow
├── LICENSE                           # MIT
├── .gitignore
├── scripts/
│   ├── __init__.py
│   ├── inspect_pdf.py                # Paged text, ToC, links, caption coords
│   ├── extract_tables_and_boxes.py   # Vector-styled tables, tcolorbox prompts, linked refs
│   ├── crop_and_verify_assets.py     # Auto & manifest croppers + verification contact sheets
│   ├── html_theme.py                 # Offline CSS, strict CSP, JS, component builders
│   └── audit_html.py                 # Automated DOM, image, table-grid, XML-escape & JS auditor
├── references/
│   ├── layout-and-cropping.md
│   ├── pedagogy-and-translation.md
│   └── prompt-cards-and-refs.md
└── assets/
    └── example_build_skeleton.py     # Minimal runnable builder template
```
