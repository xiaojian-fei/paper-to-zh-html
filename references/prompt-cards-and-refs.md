# Appendix Prompt Cards & Hyperlinked References Guide

## 1. Extracting & Rendering System Prompt / Case Boxes

Multi-agent and LLM benchmark papers often include 10–25 pages of full system prompt templates or trajectory cases inside bordered LaTeX `tcolorbox` frames in the Appendix. Follow this pattern:

1. Run `extract_tables_and_boxes.py prompts --prefix "Figure H." ...` (case-insensitive prefix matching colon, full-width colon, period, or dash captions such as `Figure H.1:`, `Figure H.1.`, or `Figure H.1：`) to locate the enclosing vector box directly above each caption and export indentation-preserved text to JSON. Repeated caption labels are preserved under unique keys (retaining `"label"` on each entry) and reported in `duplicates`; boxes missing an enclosing vector frame are logged in `errors` and reported under `skipped_prompts` during HTML assembly.
2. Render each prompt with `.prompt-card` (via `prompt_card_html` in `scripts/html_theme.py` or `prompts_json` in `edition.json`):
   - **Header bar**: Identifier + target-language/bilingual title + role/condition pill badge on the right (e.g., `Always Included`, `Defuser Only`, `Expert Only`, or `p.84`).
   - **Summary block**: Concise bullet summary in the target language covering activation conditions, key rules, and hard constraints (e.g., do not leak visual markers, forbidden formatting, victory-declaration guards).
   - **Collapsible verbatim source**: `<details class="orig-toggle">` wrapping verbatim original text inside `<pre class="orig-pre">`, preserving every character while keeping the reading flow compact. The sticky topbar `#toggle-orig` button expands or collapses all prompt cards at once (localized automatically via `target_lang` / `ui_labels`).

## 2. Escaping Agent XML Tags (Critical HTML Safety Rule)

LLM system prompts and reasoning traces frequently contain literal XML-like tags such as `<thought>`, `<thoughts>`, `<think>`, `<action>`, and `<execution-feedback>`:

- **Always escape all raw text entering `<pre class="orig-pre">` and `<code>` with `html.escape(text)`** (done automatically by `prompt_card_html`). Remember that HTML parsers still interpret unescaped tags inside `<pre>` and `<code>`, silently hiding them in browsers.
- In translated prose, write tag names as escaped entities (`&lt;thought&gt;`, `&lt;action&gt;`).
- Verify `STRAY_XML=[]` with `scripts/audit_html.py` (which inspects both opening and closing XML tags across the entire `<body>`, including `<pre>` and `<code>` blocks, while preserving verbatim template placeholders like `{{question}}` inside `<pre class="orig-pre">`).

## 3. Hanging-Indent Bibliography Extraction & URI Binding

Run `extract_tables_and_boxes.py refs` to parse single-column or two-column reference sections using hanging-indent heuristics:

- Strips running headers and page-number footers (`y < 48` or `y > page_h - 45`).
- Rejoins line-end hyphenated word/URL breaks cleanly (removing trailing `-` across wrapped lines such as `https://.../claude-son\nnet-4-6`).
- Intersects each line bounding box with PDF link annotations (`page.get_links()`) to bind verified DOI, arXiv, and official project URLs onto each entry's localized link button (`[链接]` / `[Link]`), auto-detects `arXiv:YYYY.NNNNN` IDs, and assigns stable `#ref-N` anchors.
- Filters rendered links in `build_references_html` to safe `http://`, `https://`, and `mailto:` schemes while stripping stray quotes, CJK/English trailing punctuation, and unmatched brackets from bare URLs (preserving IPv6 literals like `https://[::1]` and balanced parentheses). Keep raw unencoded URLs in `refs.json`.
