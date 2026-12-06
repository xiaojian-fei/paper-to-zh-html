# paper-to-zh-html

> **Cross-Harness Agent Skill & MCP Server: Turn academic PDFs into self-contained, offline, learner-friendly HTML reading editions in Chinese (default) or any target language.**  
> **跨平台 Agent Skill & MCP Server：将任意学术论文 PDF 拆解、精译或导读重构为自包含离线交互式精读 HTML（默认中文，支持任意目标语言与同语言交互式精读版）。**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](#prerequisites)
[![MCP 1.0 Compatible](https://img.shields.io/badge/MCP-stdio%20JSON--RPC%202.0-purple.svg)](#mcp-server-setup-cross-harness)
[![Agent Skills Compatible](https://img.shields.io/badge/Agent%20Skills-SKILL.md-teal.svg)](#skill-installation-cross-harness)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## PDF vs. HTML 阅读版

[Reflexion 图 2](https://arxiv.org/pdf/2303.11366v4#page=4) 的同图对照。HTML 版保留原图，加入章节导航、中文题注和原文页码链接。

| Original PDF · 原论文 | Reading edition · 中文精读版 |
| --- | --- |
| [![Reflexion 原论文第 4 页](assets/demo/reflexion-pdf.webp)](https://arxiv.org/pdf/2303.11366v4#page=4) | [![Reflexion 中文 HTML 精读版](assets/demo/reflexion-html.webp)](assets/demo/reflexion-html.webp) |

## Why This Exists

Reading 30–100+ page multi-agent / LLM benchmark PDFs in raw two-column layout hurts comprehension due to page jumping, unlinked citations, dense tables without visual annotations, and multi-page prompt appendices.

This repository packages BOTH:
1. **A Universal Agent Skill (`SKILL.md`)** compatible with Claude Code, OpenAI Codex CLI, Cursor, Gemini CLI, OpenCode, and Antigravity.
2. **A Zero-MCP-SDK-Dependency Stdio MCP Server (`scripts/mcp_server.py`)** written in pure Python stdlib JSON-RPC 2.0 (supporting both newline-delimited MCP stdio and `Content-Length` framing) exposing **9 tools**, **1 workflow prompt**, and **4 documentation resources**.

## Capabilities (5-Stage Pipeline)

1. **`inspect_pdf` / `read_pdf_text_slice`**: Dump paged text, outline ToC, hyperlinks, column-classified Figure/Table/Box captions (`line_assets.json`), and preview PNGs.
2. **`extract_styled_tables` / `extract_prompt_boxes` / `extract_references`**: Recover vector details that plain `pdftotext` loses—table underlines (`U`), highlight fills (`HL`), muted zeros (`~`), arrows (`▲`/`▼`), outcome icons (`✓`/`✗`/`⏱`), bordered prompt boxes with preserved indentation, and 1-col/2-col hanging-indented hyperlinked bibliography entries (with multilingual References/Appendix heading recognition).
3. **`crop_figures_auto` / `crop_from_manifest`**: Auto-crop figures above captions within column prose ceilings and tile all crops onto `_verify_sheet_*.png` contact sheets for fast visual QA.
4. **`html_theme.py` / `build_html_from_json` (Multi-Language Ready)**: Shared light/dark/print CSS, sticky collapsible sidebar TOC, global prompt-toggle (`#toggle-orig`), base64-only `<img>` inside white-backed `.fig-frame` cards, strict CSP (`default-src 'none'; ... img-src data:`), and beginner `.note` / `.fig-glossary` boxes. Defaults to **Simplified Chinese (`zh-CN`)** for full backward compatibility, and supports **`target_lang`** (`zh-CN`, `zh-TW`, `en`, `ja`, `ko`, `fr`, `de`, `es`, `pt`, `ru`, `ar` with automatic `dir="rtl"`, plus custom `ui_labels` overrides for any language—including turning dense English PDFs into same-language `en` interactive reading editions!).
5. **`audit_html`**: Automated QA gate verifying `<html lang>`, CSP, duplicate IDs, internal `#anchor` links, base64-only images + PIL decode verification, rectangular `colspan`×`rowspan` check on every `<table>`, unescaped XML tags, stray braces/`\$`, and JS syntax via `node --check`.

---

## Prerequisites

Python >= 3.10 with `pymupdf` and `pillow`:

```bash
pip install -r requirements.txt
# Or install package cleanly in editable mode (exposes `paper-to-zh-html-mcp` CLI):
pip install -e .
```

*(Note: `scripts/mcp_server.py` boots with pure Python stdlib and needs zero external MCP SDK packages; `pymupdf` and `pillow` are loaded when running PDF/image tools.)*

---

## Skill Installation (Cross-Harness)

Clone this repository into the Skill discovery path of your harness:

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

## MCP Server Setup (Cross-Harness)

Point any MCP host at `<REPO_DIR>/scripts/mcp_server.py` (or `paper-to-zh-html-mcp` after `pip install -e .`, or `uvx`):

### 1. Claude Code (`.mcp.json` or CLI)
```bash
claude mcp add paper-to-zh-html -- python3 /abs/path/to/paper-to-zh-html/scripts/mcp_server.py
```

### 2. OpenAI Codex CLI (`~/.codex/config.toml`)
Ready template: [configs/codex.toml](./configs/codex.toml)
```toml
[mcp_servers.paper-to-zh-html]
command = "python3"
args = ["/abs/path/to/paper-to-zh-html/scripts/mcp_server.py"]
```

### 3. Cursor / Gemini CLI / Antigravity / OpenCode
Ready template: [configs/mcp_servers.json](./configs/mcp_servers.json)
- Cursor: `~/.cursor/mcp.json` or `.cursor/mcp.json`
- Gemini CLI: `~/.gemini/settings.json` (under `"mcpServers"`)
- Antigravity: `~/.gemini/config/mcp_config.json`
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

### 4. VS Code Copilot (`.vscode/mcp.json`)
Ready template: [configs/vscode_mcp.json](./configs/vscode_mcp.json)

### 5. Zero-Clone Run via `uvx`
```bash
uvx --from git+https://github.com/xiaojian-fei/paper-to-zh-html paper-to-zh-html-mcp
```

---

## CLI Usage

```bash
python3 scripts/inspect_pdf.py --pdf paper.pdf --out work/ --dpi 180
python3 scripts/extract_tables_and_boxes.py tables --pdf paper.pdf --pages 5-12 --out work/tables_exact.txt
python3 scripts/extract_tables_and_boxes.py prompts --pdf paper.pdf --pages 20-27 --prefix "Figure " --out work/prompts.json
python3 scripts/extract_tables_and_boxes.py refs --pdf paper.pdf --start-page 11 --end-page 14 --out work/refs.json
python3 scripts/crop_and_verify_assets.py auto --pdf paper.pdf --assets work/line_assets.json --out work/figs/
python3 scripts/audit_html.py --html PAPER_ZH.html
```

## Directory Layout

```text
paper-to-zh-html/
├── SKILL.md                          # Universal Agent Skill instructions (CLI + MCP)
├── README.md                         # Cross-harness installation & documentation
├── pyproject.toml                    # PEP 621 package + `paper-to-zh-html-mcp` entrypoint
├── requirements.txt                  # pymupdf, pillow
├── LICENSE                           # MIT
├── .gitignore
├── configs/
│   ├── mcp_servers.json              # Claude Code / Cursor / Gemini CLI / Antigravity config
│   ├── codex.toml                    # OpenAI Codex CLI MCP config
│   └── vscode_mcp.json               # VS Code Copilot `.vscode/mcp.json` config
├── scripts/
│   ├── __init__.py
│   ├── mcp_server.py                 # Pure-stdlib stdio JSON-RPC 2.0 MCP server (9 tools, prompt, resources)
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
