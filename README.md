<div align="center">

# paper-to-zh-html

**Turn dense academic PDFs into self-contained, offline, learner-friendly HTML reading editions.**<br/>
将任意学术论文 PDF 拆解、忠实精译或导读重构为单文件离线交互式精读 HTML（默认简体中文，支持 11+ 目标语言与同语言交互式精读）。

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-2563eb?style=flat-square)](#prerequisites)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-SKILL.md-0d9488?style=flat-square)](#skill-installation)
[![MCP JSON-RPC 2.0](https://img.shields.io/badge/MCP-stdio%20JSON--RPC%202.0-4f46e5?style=flat-square)](#mcp-server-setup)
[![License: MIT](https://img.shields.io/badge/License-MIT-475569?style=flat-square)](LICENSE)

[快速上手](#start-with-a-pdf) · [Visual Demo](#visual-demo) · [Feature Highlights](#feature-highlights) · [Pipeline](#5-stage-pipeline) · [Install](#skill-installation) · [MCP Setup](#mcp-server-setup) · [CLI](#cli-usage)

</div>

---

## Start with a PDF

在已加载这个 Skill 的对话中，上传一篇能选中文字的 PDF，或给出本地文件路径。默认翻译全文，输出简体中文离线 HTML。直接复制下面任意一句即可，无需手动编辑 JSON。

| 需求 | 可以直接这样说 |
| --- | --- |
| 全文翻译 `full` | 用 paper-to-zh-html 全文翻译这篇论文，保留图表、公式、参考文献和附录。 |
| 先看摘要，再读全文 | 用 paper-to-zh-html 先给我摘要和主要结果的预览，再继续翻译全文，不用等我确认。 |
| 速读节选 `quick` | 用 paper-to-zh-html 只翻译摘要、实验结果和局限性，标明节选范围。 |
| 精读 `deep` | 用 paper-to-zh-html 全文精读，给关键公式配直观解释，说明实验在比较什么，把编者注和原文分开。 |
| 断点续译 | 用 paper-to-zh-html 从上次的工作目录继续，沿用术语表，只补未完成的段落，最后核对全文。 |

**阅读时**，用浏览器打开 HTML。点击段落下的「原文」查看对应段落，点击顶部「双语对照」展开全部原文，再点「只看译文」收起。页码对应 PDF 文件中的实际页序。

**准备续译时**，请保留整个工作目录和同一版 PDF。跨会话时把工作目录路径发给助手。仅保留导出的 HTML 可以继续阅读，但无法恢复分章进度。换了论文版本、语言或模式，请另用新目录。

**核对译文时**，可以说「对照 PDF 复核标出的数字、单位、引用和语气差异，告诉我还有哪些地方不确定」。预览中的计数包含已处理的图表和页眉页脚。HTML 检查通过不代表译文已逐段校对。纯扫描件需要先做 OCR。

For a full edition, attach the PDF and ask “Translate this paper with paper-to-zh-html. Show me the abstract first, then finish the full bilingual edition.” The host agent translates and manages the [draft files](references/build-spec.md). Local scripts handle extraction, assembly and checks without a separate translation API. The final HTML works offline.

## Visual Demo

Real `v1.1.0` output built directly from Google DeepMind's **[AlphaEvolve (`arXiv:2506.13131v1`, 2025)](https://arxiv.org/pdf/2506.13131v1#page=4)** — a **276 KB single-file offline HTML** with strict Content Security Policy (`default-src 'none'; img-src data:`), zero external requests, preserved vector figures, clickable PDF page locators, and clearly separated learner callouts.

[![Before & After: AlphaEvolve Original PDF p.4 vs. Interactive HTML Reading Edition](assets/demo/alphaevolve-hero.webp)](assets/demo/alphaevolve-hero.webp)

<p align="center">
  <sub>
    <strong>Left:</strong> Raw <a href="https://arxiv.org/pdf/2506.13131v1#page=4">AlphaEvolve PDF (p. 4)</a> ·
    <strong>Right:</strong> Offline <code>alphaevolve_zh.html</code> with sticky TOC, faithful Chinese caption, expandable original caption, PDF page anchor, and separated <code>读图要点</code> callout. Click image for full resolution.
  </sub>
</p>

---

## Feature Highlights

### Dark Mode & White-Backed Scientific Figures

Scientific plots and architecture diagrams are embedded as base64 data URIs inside crisp white `.fig-frame` cards, preventing dark-mode inversion artifacts while keeping learner walkthroughs (`读图要点`) visually separated from faithful translations.

[![Dark Mode Showcase: AlphaEvolve Figure 5 on White-Backed Frame](assets/demo/alphaevolve-dark.webp)](assets/demo/alphaevolve-dark.webp)

### Vector-Faithful Scientific Tables

Plain `pdftotext` flattens visual table semantics. `extract_tables_and_boxes.py` inspects PyMuPDF vector drawings and text runs to preserve **bold**, <u>underlines (`U`)</u>, highlight fills (`HL`), muted zeros (`~`), directional deltas (`▲`/`▼`), outcome glyphs (`✓`/`✗`/`⏱`), footnotes, and clickable `[N]` bibliography links.

[![Vector-Faithful Table Showcase: AlphaEvolve Table 2 Strassen 49 to 48](assets/demo/alphaevolve-table.webp)](assets/demo/alphaevolve-table.webp)

### Collapsible Appendix Prompt Cards

Multi-page system prompts and `tcolorbox` code listings are converted into scannable structural summaries paired with expandable verbatim English templates—plus a single header button (`展开全部英文原提示`) to toggle every prompt across the paper at once.

[![Collapsible Prompt Cards Showcase: AlphaEvolve Figure 3(b) and 3(c)](assets/demo/alphaevolve-prompts.webp)](assets/demo/alphaevolve-prompts.webp)

---

## Why `paper-to-zh-html`?

Reading 30–100+ page LLM / benchmark papers in raw two-column PDFs breaks focus through constant page-jumping, unlinked citations, flattened benchmark tables, and massive prompt appendices.

| Dimension | Raw Academic PDF | Generic PDF / LLM Translation | `paper-to-zh-html` |
| :--- | :--- | :--- | :--- |
| **Figures & Layout** | Two-column jumping; cramped margins | Often drops or mis-crops subpanels | Column-aware auto/manifest cropping + `_verify_sheet_*.png` visual QA + white-backed `.fig-frame` |
| **Dense Tables** | Static; hard to scan across pages | Loses bold/underlines/highlight fills/arrows | Vector-extracted `U` / `HL` / `~` / `▲▼` / `✓✗⏱` + HTML5 grid audit |
| **Citations & Prompts** | Unlinked footnotes; multi-page prompt walls | Walls of translated prompt text | Clickable `[N]` → `#ref-N` links + collapsible verbatim prompt cards with global toggle |
| **Pedagogy vs. Fidelity** | No reading aids | Mixes paraphrasing with translation | Strictly separated faithful translation + distinct learner `.note` / `.fig-glossary` callouts + 1-based PDF page locators |
| **Portability & QA** | Requires PDF viewer | External CDN / broken images | 100% offline single HTML, strict CSP, Light/Dark/Print CSS, automated `audit_html.py` gate |

This repository ships **both**:
1. **A Universal Agent Skill ([`SKILL.md`](SKILL.md))** compatible with Claude Code, OpenAI Codex CLI, Cursor, Gemini CLI, OpenCode, WorkBuddy, and Antigravity.
2. **A Zero-SDK Stdio MCP Server ([`scripts/mcp_server.py`](scripts/mcp_server.py))** built on pure Python stdlib JSON-RPC 2.0 (supporting both newline-delimited stdio and `Content-Length` framing) exposing **9 tools**, **1 workflow prompt**, and **5 documentation resources**.

---

## 5-Stage Pipeline

| Stage | Scripts / MCP Tools | What It Does |
| :--- | :--- | :--- |
| **1. Inspect** | `inspect_pdf.py` · `inspect_pdf` · `read_pdf_text_slice` | Extracts paged text, outline ToC, hyperlinks, column-classified Figure/Table/Box coordinates (`line_assets.json`), preview PNGs, and scanned-PDF warnings. |
| **2. Extract Cues** | `extract_tables_and_boxes.py` · `extract_styled_tables` · `extract_prompt_boxes` · `extract_references` | Recovers vector table annotations (`U`/`HL`/`~`/`▲`/`▼`/`✓`/`✗`/`⏱`), bordered prompt boxes with preserved indentation, and 1-col/2-col hyperlinked references. |
| **3. Crop & QA** | `crop_and_verify_assets.py` · `crop_figures_auto` · `crop_from_manifest` | Auto-crops figures within column prose ceilings (or exact manual manifests) and tiles crops onto `_verify_sheet_*.png` contact sheets for fast visual inspection. |
| **4. Assemble HTML** | `build_html.py` · `html_theme.py` · `source_notes.py` · `build_html_from_json` | Compiles a single offline HTML with Light/Dark/Print CSS, sticky collapsible TOC, strict CSP, base64 figures, **11+ built-in locales** (`zh-CN` default, `zh-TW`, `en`, `ja`, `ko`, `fr`, `de`, `es`, `pt`, `ru`, `ar` with `dir="rtl"`), and custom `ui_labels` overrides. |
| **5. Audit Gate** | `audit_html.py` · `audit_html` | Runs automated QA checks on `<html lang>`, CSP, duplicate IDs, broken `#anchor` links, base64 image decode, rectangular `colspan`×`rowspan` grids, stray XML tags / braces, and JS syntax via `node --check`. |

---

## Prerequisites

Python **>= 3.10** with `pymupdf` and `pillow`:

```bash
pip install -r requirements.txt
# Or install cleanly in editable mode (also registers `paper-to-zh-html-mcp`):
pip install -e .
```

> **Note:** `scripts/mcp_server.py` boots with pure Python stdlib and requires zero external MCP SDK packages; `pymupdf` and `pillow` are loaded when running PDF/image tools. This repository's code is MIT-licensed; `pymupdf` is a third-party runtime dependency dual-licensed under AGPL / commercial terms by Artifex.

---

## Skill Installation

Clone this repository into the skill discovery directory for your agent harness:

| Harness | Personal / Global Skill Path | Project / Workspace Skill Path |
| :--- | :--- | :--- |
| **Claude Code** | `~/.claude/skills/paper-to-zh-html` | `.claude/skills/paper-to-zh-html` |
| **OpenAI Codex CLI** | `~/.agents/skills/paper-to-zh-html` | `.agents/skills/paper-to-zh-html` |
| **Cursor** | `~/.cursor/skills/paper-to-zh-html` | `.cursor/skills/paper-to-zh-html` |
| **Gemini CLI** | `~/.gemini/skills/paper-to-zh-html` | `.gemini/skills/paper-to-zh-html` |
| **Antigravity** | `~/.gemini/config/skills/paper-to-zh-html` | `.agents/skills/paper-to-zh-html` |

```bash
git clone https://github.com/xiaojian-fei/paper-to-zh-html.git /path/to/skills/paper-to-zh-html
```

---

## MCP Server Setup

Point the MCP host at `<REPO_DIR>/scripts/mcp_server.py` using the Python interpreter that has the PDF dependencies. If the skill has a local environment, use the absolute path to `work/.venv/bin/python` in place of `python3`. An editable install also provides `paper-to-zh-html-mcp`.

The `paper_to_zh_html_workflow` prompt accepts `pdf_path`, `out_html`, optional `target_lang` and `mode` (`full`, `quick`, `deep`). When calling tools directly, pass the mode as `draft` to `inspect_pdf`. Set `skip_render=true` for a text-first pass or use `render_pages="1,4-6"` for selected page images. Call `build_html_from_json` with `preview=true` and a separate output path to inspect a partial draft.

### Claude Code
```bash
claude mcp add paper-to-zh-html -- python3 /abs/path/to/paper-to-zh-html/scripts/mcp_server.py
```

### OpenAI Codex CLI (`~/.codex/config.toml`)
Template: [`configs/codex.toml`](configs/codex.toml)
```toml
[mcp_servers.paper-to-zh-html]
command = "python3"
args = ["/abs/path/to/paper-to-zh-html/scripts/mcp_server.py"]
```

### Cursor / Gemini CLI / Antigravity
Template: [`configs/mcp_servers.json`](configs/mcp_servers.json) (`~/.cursor/mcp.json`, `~/.gemini/settings.json`, or `~/.gemini/config/mcp_config.json`)
```json
{
  "mcpServers": {
    "paper-to-zh-html": {
      "command": "python3",
      "args": ["/abs/path/to/paper-to-zh-html/scripts/mcp_server.py"]
    }
  }
}
```

<details>
<summary><strong>More clients: OpenCode, VS Code Copilot, and <code>uvx</code> zero-clone</strong></summary>

#### OpenCode (`opencode.json`)
```json
{
  "mcp": {
    "servers": {
      "paper-to-zh-html": {
        "type": "local",
        "command": ["python3", "/abs/path/to/paper-to-zh-html/scripts/mcp_server.py"]
      }
    }
  }
}
```

#### VS Code Copilot (`.vscode/mcp.json`)
Use [`configs/vscode_mcp.json`](configs/vscode_mcp.json).

#### Zero-Clone Run via `uvx`
```bash
uvx --from git+https://github.com/xiaojian-fei/paper-to-zh-html paper-to-zh-html-mcp
```

</details>

---

## CLI Usage

Run these examples from the skill directory. If the local environment is already set up, run `source work/.venv/bin/activate` first. The CLI prepares a draft for the host agent or a human translator. It does not generate translated prose on its own.

```bash
python3 scripts/inspect_pdf.py --pdf paper.pdf --out work/paper_slug --draft full --skip-render
# The host fills glossary.json and sections/*.json, starting with the abstract.
python3 scripts/build_html.py --spec work/paper_slug/edition.json --preview --out work/paper_slug/preview.html --review-out preview-review.json
# Adapt the following pages to the paper. Attach verified assets and complete the draft before final export.
python3 scripts/extract_tables_and_boxes.py tables --pdf paper.pdf --pages 5-12 --out work/paper_slug/tables_exact.txt
python3 scripts/extract_tables_and_boxes.py prompts --pdf paper.pdf --pages 20-27 --prefix "Figure " --out work/paper_slug/prompts.json
python3 scripts/extract_tables_and_boxes.py refs --pdf paper.pdf --start-page 11 --end-page 14 --out work/paper_slug/refs.json
python3 scripts/crop_and_verify_assets.py auto --pdf paper.pdf --assets work/paper_slug/line_assets.json --out work/paper_slug/figs/
python3 scripts/build_html.py --spec work/paper_slug/edition.json --out PAPER_ZH.html --review-out review.json
python3 scripts/audit_html.py --html PAPER_ZH.html
```

To resume, run the preview command again and inspect `translation.sections[].pending` in `work/paper_slug/preview-review.json`. Relative `--review-out` paths resolve next to the spec. The final build rejects blank translation slots in `full` and `deep` mode. Check `translation_flags` in `review.json` against the PDF before signing off.

---

## Marketplace Distribution

[`packaging/stage_market.py`](packaging/stage_market.py) stages and validates pure-text distribution bundles tailored to each Agent Skill marketplace (automatically excluding binary `assets/demo/*.webp` previews and validating UTF-8, Python AST, and Markdown links before atomic output):

| Target | Bundle Contents | Key Adaptations |
| :--- | :--- | :--- |
| `--target agensi` | 12 pure-text files | Single-file isolated execution: inlines `html_theme.py` + `source_notes.py` into `scripts/build_html.py`, adds `LICENSE.txt`, adapts `SKILL.md` for Agensi on-demand file loading. |
| `--target workbuddy` | 18 files | Injects all 8 required top-level `SKILL.md` YAML metadata fields + generates `manifest.json`. |
| `--target skillexchange` | 17 files | Clean pure-text bundle with full CLI + MCP scripts, skeleton template, and references. |

```bash
python3 packaging/stage_market.py --target agensi --stage-dir /tmp/stage-agensi --zip /tmp/paper-to-zh-html-agensi.zip
```

---

<details>
<summary><strong>Directory Layout</strong></summary>

```text
paper-to-zh-html/
├── SKILL.md                          # Universal Agent Skill workflow (CLI + MCP)
├── README.md                         # Showcase & cross-harness documentation
├── pyproject.toml                    # PEP 621 package + `paper-to-zh-html-mcp` entrypoint
├── requirements.txt                  # pymupdf, pillow
├── LICENSE                           # MIT
├── configs/
│   ├── mcp_servers.json              # Cursor / Gemini CLI / Antigravity MCP config
│   ├── codex.toml                    # OpenAI Codex CLI MCP config
│   └── vscode_mcp.json               # VS Code Copilot `.vscode/mcp.json` config
├── scripts/
│   ├── __init__.py
│   ├── mcp_server.py                 # Pure-stdlib stdio JSON-RPC 2.0 MCP server (9 tools, prompt, 5 resources)
│   ├── inspect_pdf.py                # Paged text, ToC, links, caption coords, scanned-PDF detection
│   ├── extract_tables_and_boxes.py   # Vector-styled tables, tcolorbox prompts, linked refs
│   ├── crop_and_verify_assets.py     # Auto & manifest croppers + verification contact sheets
│   ├── build_html.py                 # Standalone JSON-spec HTML builder CLI
│   ├── source_notes.py               # 1-based PDF page locators & review checklist tracking
│   ├── html_theme.py                 # Offline CSS, strict CSP, JS, 11+ locale builders
│   └── audit_html.py                 # Automated DOM, image, table-grid, XML-escape & JS auditor
├── references/
│   ├── build-spec.md                 # JSON spec schema & independent review workflow
│   ├── layout-and-cropping.md        # Multi-column cropping & vector cue recovery guide
│   ├── pedagogy-and-translation.md   # Translation fidelity & learner callouts guide
│   └── prompt-cards-and-refs.md      # Collapsible prompt cards & hyperlinked refs guide
├── packaging/
│   └── stage_market.py               # Non-destructive packager for Agensi / WorkBuddy / SkillExchange
└── assets/
    ├── demo/                         # AlphaEvolve (arXiv:2506.13131v1) showcase WebPs
    └── example_build_skeleton.py     # Minimal runnable builder template
```

</details>

---

## License & Attribution

- Code & skill assets: [MIT License](LICENSE).
- Runtime dependency note: `pymupdf` is licensed separately by Artifex under AGPL / commercial terms.
- Visual showcase excerpts are rendered from Google DeepMind's *AlphaEvolve: A coding agent for scientific and algorithmic discovery* ([arXiv:2506.13131v1](https://arxiv.org/abs/2506.13131), 2025) for technical demonstration purposes.
