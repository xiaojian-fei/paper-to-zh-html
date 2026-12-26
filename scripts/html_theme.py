# -*- coding: utf-8 -*-
"""Step 4 shared library: Offline CSS, strict CSP, vanilla JS controls, and reusable HTML component builders."""

from __future__ import annotations

import base64
import html
import io
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

try:
    from .source_notes import source_note
except ImportError:
    from source_notes import source_note


CSP_POLICY = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src data:; base-uri 'none'; form-action 'none'"
)

CSS = r""":root {
  --bg: #f8fafc;
  --surface: #ffffff;
  --surface-2: #f1f5f9;
  --text: #1e293b;
  --text-muted: #526074;
  --border: #cbd5e1;
  --accent: #0f4c81;
  --accent-soft: #e0f2fe;
  --note-bg: #f0f9ff;
  --note-border: #0284c7;
  --warn-bg: #fff7ed;
  --warn-border: #ea580c;
  --code-bg: #f8fafc;
  --callout-bg: #eff6ff;
  --callout-border: #3b82f6;
  --hl-yellow: #fef08a;
  --hl-yellow-text: #1e293b;
  --shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
}
[data-theme="dark"] {
  --bg: #0f172a;
  --surface: #1e293b;
  --surface-2: #273449;
  --text: #e2e8f0;
  --text-muted: #94a3b8;
  --border: #334155;
  --accent: #60a5fa;
  --accent-soft: #1e3a5f;
  --note-bg: #0c263d;
  --note-border: #38bdf8;
  --warn-bg: #2e180c;
  --warn-border: #fb923c;
  --code-bg: #141e2e;
  --callout-bg: #172a45;
  --callout-border: #60a5fa;
  --hl-yellow: #713f12;
  --hl-yellow-text: #fef9c3;
  --shadow: 0 2px 12px rgba(0, 0, 0, 0.35);
}
*, *::before, *::after { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 76px; }
body {
  margin: 0;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.82;
  font-size: 16px;
}
html:lang(ja) body { font-family: "Hiragino Sans", "Yu Gothic", "Noto Sans JP", system-ui, -apple-system, sans-serif; }
html:lang(ko) body { font-family: "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", system-ui, -apple-system, sans-serif; }
html:lang(en) body { font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif; }
a { color: var(--accent); text-underline-offset: 3px; overflow-wrap: anywhere; }
a:hover { text-decoration-thickness: 2px; }
.topbar {
  position: sticky; top: 0; z-index: 100;
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 10px 20px;
  background: var(--surface); border-bottom: 1px solid var(--border);
  box-shadow: var(--shadow);
}
.brand { font-weight: 700; font-size: 15px; color: var(--accent); display: flex; align-items: center; gap: 10px; }
.brand-sub { font-weight: 400; font-size: 13px; color: var(--text-muted); }
.top-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
button.btn {
  padding: 6px 12px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--surface-2); color: var(--text); font-size: 13px; cursor: pointer;
}
button.btn:hover { border-color: var(--accent); color: var(--accent); }
.layout {
  max-width: 1460px; margin: 0 auto;
  display: grid; grid-template-columns: 295px minmax(0, 1fr); gap: 28px;
  padding: 24px 22px 72px;
}
.sidebar {
  position: sticky; top: 68px; align-self: start;
  max-height: calc(100vh - 88px); overflow-y: auto;
  background: var(--surface); border: 1px solid var(--border); border-radius: 10px;
  padding: 14px 12px; box-shadow: var(--shadow); font-size: 13.5px;
}
.toc-title { font-weight: 700; margin: 4px 6px 10px; color: var(--accent); font-size: 14px; }
.toc-list { list-style: none; margin: 0; padding: 0; }
.toc-list li { margin: 2px 0; }
.toc-list a {
  display: block; padding: 4px 8px; border-radius: 6px; text-decoration: none;
  color: var(--text-muted); line-height: 1.4;
}
.toc-list a:hover { background: var(--surface-2); color: var(--text); }
.toc-list a.active { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.toc-sub { padding-inline-start: 14px; font-size: 12.8px; }
.badge a { text-decoration: none; }
figure.fig-box, .table-wrap, .prompt-card, ol.ref-list li { scroll-margin-top: 76px; }
ol.ref-list li:target, figure.fig-box:target, .table-wrap:target, .prompt-card:target {
  outline: 2px solid var(--accent); outline-offset: 4px; border-radius: 6px;
}
body.toc-collapsed .layout { grid-template-columns: minmax(0, 1fr); }
body.toc-collapsed .sidebar { display: none; }
.main { min-width: 0; }
.paper-hero {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 28px 32px; margin-bottom: 24px; box-shadow: var(--shadow);
}
.badges { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.badge {
  display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 600;
  background: var(--accent-soft); color: var(--accent); border: 1px solid var(--border);
}
.paper-title-zh { font-size: 27px; font-weight: 800; line-height: 1.3; margin: 6px 0 8px; }
.paper-title-en { font-size: 15px; color: var(--text-muted); margin: 0 0 14px; font-weight: 500; }
.authors { font-size: 14px; color: var(--text-muted); line-height: 1.6; }
section.sec {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 26px 32px; margin-bottom: 24px; box-shadow: var(--shadow);
  scroll-margin-top: 72px;
}
h2.sec-h {
  margin: 0 0 16px; padding-bottom: 8px; border-bottom: 2px solid var(--accent-soft);
  font-size: 22px; color: var(--accent);
}
h3.sub-h { margin: 24px 0 10px; font-size: 18px; color: var(--text); scroll-margin-top: 72px; }
h4.sub-h2 { margin: 18px 0 8px; font-size: 16px; color: var(--accent); scroll-margin-top: 72px; }
p { margin: 11px 0; text-align: justify; }
ul, ol { margin: 8px 0 12px; margin-inline-start: 22px; }
li { margin: 5px 0; }
code {
  font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", Menlo, monospace;
  font-size: 0.87em; background: var(--surface-2); padding: 1px 5px; border-radius: 4px;
}
pre code { background: none; padding: 0; font-size: inherit; }
.note, .warn-box, .callout-box {
  border-radius: 8px; padding: 13px 16px; margin: 14px 0; font-size: 14.8px; line-height: 1.68;
}
.note { background: var(--note-bg); border-inline-start: 4px solid var(--note-border); }
.warn-box { background: var(--warn-bg); border-inline-start: 4px solid var(--warn-border); }
.callout-box { background: var(--callout-bg); border-inline-start: 4px solid var(--callout-border); }
.note-title { font-weight: 700; display: block; margin-bottom: 4px; color: var(--accent); }
.warn-box .note-title { color: var(--warn-border); }
figure.fig-box {
  margin: 18px 0; padding: 14px; border: 1px solid var(--border);
  border-radius: 10px; background: var(--surface-2);
}
.fig-frame {
  background: #ffffff; border: 1px solid var(--border); border-radius: 8px;
  padding: 10px; text-align: center; overflow-x: auto;
}
.fig-frame img { max-width: 100%; height: auto; display: inline-block; }
figcaption.fig-cap { margin-top: 10px; font-size: 14px; color: var(--text-muted); line-height: 1.6; }
figcaption.fig-cap strong { color: var(--text); }
.fig-glossary {
  margin-top: 10px; padding: 10px 14px; border-radius: 8px;
  background: var(--note-bg); border-inline-start: 3px solid var(--note-border); font-size: 14px;
}
.source-note { margin-block: 8px; color: var(--text-muted); font-size: .85rem; }
.source-original p { white-space: pre-wrap; margin: .4em 0; }
.fig-glossary summary, .source-original summary { cursor: pointer; }
.table-scroll { overflow: auto; max-block-size: 70vh; }
.table-scroll thead { position: sticky; inset-block-start: 0; z-index: 2; }
.table-scroll .row-label {
  position: sticky; inset-inline-start: 0; z-index: 1;
  background: var(--surface-2); min-inline-size: 9em;
}
.table-scroll:focus-visible, summary:focus-visible, button.btn:focus-visible, .toc-list a:focus-visible {
  outline: 2px solid currentColor; outline-offset: 2px;
}
@media print {
  .table-scroll { overflow: visible; max-block-size: none; }
  .table-scroll thead, .table-scroll .row-label { position: static; }
}
.fig-grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }
.table-wrap {
  margin: 18px 0; border: 1px solid var(--border); border-radius: 10px;
  background: var(--surface); padding: 12px 14px; overflow-x: auto;
}
.tbl-cap { font-size: 14px; color: var(--text-muted); margin-bottom: 10px; line-height: 1.55; }
.tbl-cap strong { color: var(--text); }
table.paper-table {
  width: 100%; border-collapse: collapse; font-size: 13px; line-height: 1.4;
}
table.paper-table th, table.paper-table td {
  border: 1px solid var(--border); padding: 5px 7px; text-align: center; vertical-align: middle;
}
table.paper-table th {
  background: var(--surface-2); font-weight: 700; color: var(--text);
}
table.paper-table td.left, table.paper-table th.left { text-align: left; }
table.paper-table td.right { text-align: right; font-variant-numeric: tabular-nums; }
table.paper-table tr.avg-row td, table.paper-table tr.avg-row th {
  background: var(--surface-2); font-weight: 700;
}
table.paper-table tr.sec-row td, table.paper-table tr.sec-row th {
  background: var(--accent-soft); font-weight: 700; color: var(--accent); text-align: left;
}
.tbl-note { margin-top: 8px; font-size: 12.6px; color: var(--text-muted); line-height: 1.55; }
.ico, .ico-mod, .ico-out {
  height: 15px; width: auto; vertical-align: -3px; display: inline-block;
  background: #ffffff; border-radius: 3px; padding: 1px;
}
.muted { color: #8c96a4; }
.ul { text-decoration: underline; text-underline-offset: 2px; font-weight: 700; }
.hl-yellow { background: var(--hl-yellow); color: var(--hl-yellow-text); padding: 1px 4px; border-radius: 3px; font-weight: 700; }
.up-arr { color: #009e73; font-size: 11px; font-weight: 700; }
.dn-arr { color: #cf2e05; font-size: 11px; font-weight: 700; }
.fn { font-size: 13.3px; color: var(--text-muted); border-top: 1px dashed var(--border); padding-top: 8px; margin-top: 14px; }
.fn p { margin: 4px 0; }
.eq-row {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px;
  padding: 12px 18px; margin: 14px 0; font-family: "Cambria Math", "Times New Roman", serif; font-size: 17px;
}
.eq-num { color: var(--text-muted); font-size: 14px; font-family: system-ui, sans-serif; }
.prompt-card {
  border: 1px solid var(--border); border-radius: 10px; background: var(--surface-2);
  padding: 14px 16px; margin: 14px 0;
}
.prompt-hdr {
  display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
  margin-bottom: 8px; border-bottom: 1px solid var(--border); padding-bottom: 6px;
}
.prompt-title { font-weight: 700; color: var(--accent); font-size: 15px; }
.prompt-cond {
  font-size: 12px; padding: 2px 8px; border-radius: 999px;
  background: var(--accent-soft); color: var(--accent); border: 1px solid var(--border); font-weight: 600;
}
.prompt-zh { font-size: 14.3px; line-height: 1.65; margin-bottom: 6px; }
details.orig-toggle { margin-top: 8px; }
details.orig-toggle summary {
  cursor: pointer; font-size: 13px; color: var(--accent); font-weight: 600; user-select: none;
}
pre.orig-pre {
  margin: 8px 0 0; padding: 12px 14px; border-radius: 8px;
  background: var(--code-bg); border: 1px solid var(--border);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.3px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; overflow-x: auto;
}
.parallel { position: relative; margin-block: 1.1em; overflow-wrap: anywhere; }
.parallel p { margin: 0; white-space: pre-line; }
.parallel .source-note { margin: 4px 0 0; font-size: 12px; }
.parallel-source { margin-top: 4px; font-size: 12px; }
.parallel:has(.parallel-source:not([open])) { display: grid; grid-template-columns: minmax(0, 1fr) auto; }
.parallel:has(.parallel-source:not([open])) .translated { display: contents; }
.parallel .translated p { grid-column: 1 / -1; }
.parallel-source:not([open]) { grid-column: 2; grid-row: 2; }
.parallel-source summary { color: var(--accent); cursor: pointer; width: fit-content; }
.parallel-source pre.orig-pre {
  font: 15px/1.65 system-ui, sans-serif; background: var(--surface-2); border: 0;
  white-space: pre-line; overflow-wrap: anywhere; color: var(--text); margin-top: 4px;
}
.parallel .note { grid-column: 1 / -1; }
@media (min-width: 1100px) {
  .parallel:has(.parallel-source[open]) {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 24px;
  }
  .parallel-source[open] { margin-top: 0; }
}
@media (max-width: 700px) {
  .topbar:has(#toggle-parallel) { padding: 8px; }
  .topbar:has(#toggle-parallel) .brand { display: none; }
  .topbar:has(#toggle-parallel) .top-actions { gap: 5px; }
  .topbar:has(#toggle-parallel) button { padding: 5px 7px; }
  .layout:has(.parallel) { padding-inline: 10px; }
  section.sec:has(.parallel) { padding: 16px; }
}
ol.ref-list { padding-left: 24px; font-size: 13.6px; line-height: 1.6; }
ol.ref-list li { margin: 6px 0; }
ol.ref-list a { color: var(--accent); word-break: break-all; }
@media (max-width: 980px) {
  .layout { grid-template-columns: minmax(0, 1fr); }
  .sidebar { position: static; max-height: none; }
}
@media print {
  .topbar, .sidebar { display: none !important; }
  .layout { display: block; padding: 0; }
  section.sec, .paper-hero { box-shadow: none; break-inside: avoid-page; }
}
"""


_IMAGE_EXT_MIME: dict[str, str] = {
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".webp": "webp",
}


def encode_image(path: Path, *, optimize: bool = False) -> str:
    """Encode PNG/JPEG/WebP as offline data URI; for PNG, optionally substitute smaller pixel-identical lossless WebP."""
    payload = path.read_bytes()
    ext = path.suffix.lower()
    fmt = _IMAGE_EXT_MIME.get(ext, "png")
    if optimize and fmt == "png":
        from PIL import Image, features

        if features.check("webp"):
            with Image.open(io.BytesIO(payload)) as original:
                # Keep tagged color and display metadata in the original format.
                if not any(k in original.info for k in ("icc_profile", "gamma", "srgb", "exif")):
                    pixels = original.convert("RGBA")
                    candidate = io.BytesIO()
                    try:
                        pixels.save(candidate, format="WEBP", lossless=True, exact=True)
                        if len(candidate.getbuffer()) < len(payload):
                            with Image.open(candidate) as converted:
                                if converted.convert("RGBA").tobytes() == pixels.tobytes():
                                    payload, fmt = candidate.getvalue(), "webp"
                    except (OSError, ValueError):
                        pass
    return f"data:image/{fmt};base64," + base64.b64encode(payload).decode("ascii")


def encode_png(path: Path, *, optimize: bool = False) -> str:
    """Keep PNG unless a smaller lossless WebP preserves the source pixels."""
    return encode_image(path, optimize=optimize)


def load_b64_dir_with_paths(
    figs_dir: Path, skip_prefix: str = "_verify", *, optimize: bool = False
) -> tuple[dict[str, str], dict[str, Path]]:
    """Encode PNG/JPEG/WebP assets keyed by stem, rejecting ambiguous duplicate stems across formats."""
    out: dict[str, str] = {}
    paths: dict[str, Path] = {}
    for p in sorted(figs_dir.iterdir()):
        if not p.is_file() or p.suffix.lower() not in _IMAGE_EXT_MIME:
            continue
        if skip_prefix and p.name.startswith(skip_prefix):
            continue
        if p.stem in paths:
            raise ValueError(
                f"Ambiguous duplicate figure stem {p.stem!r} in {figs_dir}: "
                f"{paths[p.stem].name} vs {p.name}; remove one or rename so stems are unique."
            )
        resolved = p.resolve()
        paths[p.stem] = resolved
        out[p.stem] = encode_image(resolved, optimize=optimize)
    return out, paths


def load_b64_dir(figs_dir: Path, skip_prefix: str = "_verify", *, optimize: bool = False) -> dict[str, str]:
    """Encode PNG/JPEG/WebP assets as offline image data URIs keyed by filename stem."""
    out, _ = load_b64_dir_with_paths(figs_dir, skip_prefix=skip_prefix, optimize=optimize)
    return out


def ico_img(b64: dict[str, str], name: str, alt: str = "", cls: str = "ico") -> str:
    a = html.escape(alt, quote=True)
    return f'<img class="{cls}" src="{b64[name]}" alt="{a}" title="{a}">'


def fig_html(
    b64: dict[str, str], key: str, fid: str, cap_zh: str, glossary_zh: str = "",
    max_w: str = "100%", *, source: dict | None = None, alt: str = "",
    lazy: bool = False, glossary_label: str = "Reading notes",
    collapsible_glossary: bool = False,
    original_caption_label: str = "Original caption",
) -> str:
    if not glossary_zh:
        glo = ""
    elif collapsible_glossary:
        glo = f'<details class="fig-glossary"><summary>{html.escape(glossary_label)}</summary>{glossary_zh}</details>'
    else:
        glo = f'<div class="fig-glossary">{glossary_zh}</div>'
    escaped_id = html.escape(fid, quote=True)
    alt_text = html.escape(alt or fid, quote=True)
    loading = ' loading="lazy" decoding="async"' if lazy else ""
    return (
        f'<figure class="fig-box" id="{escaped_id}">'
        f'<div class="fig-frame"><img src="{b64[key]}" alt="{alt_text}"'
        f'{loading} style="max-width:{html.escape(max_w, quote=True)};"></div>'
        f'<figcaption class="fig-cap">{cap_zh}{source_note(source, original_caption_label=original_caption_label)}</figcaption>'
        f'{glo}</figure>'
    )


def wrap_tbl(
    tid: str, caption_zh: str, table_inner: str, note_html: str = "", *,
    source: dict | None = None, scroll: bool = False,
    original_caption_label: str = "Original caption",
) -> str:
    n = f'<div class="tbl-note">{note_html}</div>' if note_html else ""
    anchor = html.escape(tid, quote=True)
    table = f'<table class="paper-table" aria-labelledby="{anchor}-caption">{table_inner}</table>'
    if scroll:
        table = f'<div class="table-scroll" role="region" tabindex="0" aria-labelledby="{anchor}-caption">{table}</div>'
    return (
        f'<div class="table-wrap" id="{anchor}">'
        f'<div class="tbl-cap" id="{anchor}-caption">{caption_zh}{source_note(source, original_caption_label=original_caption_label)}</div>'
        f'{table}{n}</div>'
    )


def num_cell(val_str: str) -> str:
    """Render numeric cell with micro-shorthand: '_' underline, '~' muted, '!' bold/yellow, '▲'/'▼' diff arrows."""
    s = val_str
    ul = "_" in s
    muted = "~" in s
    bold = "*" in s
    hl = "!" in s
    up = "▲" in s
    dn = "▼" in s
    clean = s.replace("_", "").replace("~", "").replace("*", "").replace("!", "").replace("▲", "").replace("▼", "")
    cls = []
    if muted:
        cls.append("muted")
    if ul:
        cls.append("ul")
    if hl:
        cls.append("hl-yellow")
    inner = html.escape(clean)
    if bold:
        inner = f"<strong>{inner}</strong>"
    if cls:
        inner = f'<span class="{" ".join(cls)}">{inner}</span>'
    arr = ""
    if up:
        arr = ' <span class="up-arr">▲</span>'
    elif dn:
        arr = ' <span class="dn-arr">▼</span>'
    return f"{inner}{arr}"


def eq_row(
    formula_html: str, eq_num: str, *, anchor: str = "", source: dict | None = None,
    original_caption_label: str = "Original caption",
) -> str:
    row = f'<div class="eq-row"><span>{formula_html}</span><span class="eq-num">({html.escape(eq_num)})</span></div>'
    if not anchor and not source:
        return row
    identifier = f' id="{html.escape(anchor, quote=True)}"' if anchor else ""
    return f'<div{identifier}>{row}{source_note(source, original_caption_label=original_caption_label)}</div>'


UI_LOCALES: dict[str, dict[str, str]] = {
    "zh-CN": {
        "html_lang": "zh-CN",
        "dir": "ltr",
        "toc_title": "全篇导航目录",
        "toc_toggle": "显示 / 隐藏目录",
        "theme_toggle": "浅色 / 深色主题",
        "orig_expand_all": "展开全部英文原提示",
        "orig_collapse_all": "收起全部英文原提示",
        "orig_summary_prefix": "展开原文英文模板",
        "orig_caption_label": "查看原文题注",
        "glossary_label": "读图提示",
        "paren_open": "（",
        "paren_close": "）",
        "ref_link_label": "[链接]",
        "refs_sec_title": "参考文献 (References)",
        "refs_toc_label": "参考文献 ({count}篇)",
        "prompts_sec_title": "附录：模块化系统提示模板",
        "prompts_toc_label": "系统提示模板 ({count})",
        "default_title": "论文中文精读版",
        "default_brand": "Paper ZH Reader",
        "default_subtitle": "完整离线精读版",
    },
    "zh-TW": {
        "html_lang": "zh-TW",
        "dir": "ltr",
        "toc_title": "全篇導覽目錄",
        "toc_toggle": "顯示 / 隱藏目錄",
        "theme_toggle": "淺色 / 深色主題",
        "orig_expand_all": "展開全部原文提示",
        "orig_collapse_all": "收起全部原文提示",
        "orig_summary_prefix": "展開原文範本",
        "orig_caption_label": "檢視原文題注",
        "glossary_label": "讀圖提示",
        "paren_open": "（",
        "paren_close": "）",
        "ref_link_label": "[連結]",
        "refs_sec_title": "參考文獻 (References)",
        "refs_toc_label": "參考文獻 ({count}篇)",
        "prompts_sec_title": "附錄：模組化系統提示範本",
        "prompts_toc_label": "系統提示範本 ({count})",
        "default_title": "論文繁體中文精讀版",
        "default_brand": "Paper ZH Reader",
        "default_subtitle": "完整離線精讀版",
    },
    "en": {
        "html_lang": "en",
        "dir": "ltr",
        "toc_title": "Table of Contents",
        "toc_toggle": "Toggle Contents",
        "theme_toggle": "Light / Dark Theme",
        "orig_expand_all": "Expand All Original Prompts",
        "orig_collapse_all": "Collapse All Original Prompts",
        "orig_summary_prefix": "Show Original Source Template",
        "orig_caption_label": "Original caption",
        "glossary_label": "Reading notes",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[Link]",
        "refs_sec_title": "References",
        "refs_toc_label": "References ({count})",
        "prompts_sec_title": "Appendix: Modular System Prompt Templates",
        "prompts_toc_label": "Prompt Templates ({count})",
        "default_title": "Interactive Paper Reading Edition",
        "default_brand": "Paper Reader",
        "default_subtitle": "Self-Contained Offline Edition",
    },
    "ja": {
        "html_lang": "ja",
        "dir": "ltr",
        "toc_title": "目次",
        "toc_toggle": "目次を表示 / 非表示",
        "theme_toggle": "ライト / ダーク切替",
        "orig_expand_all": "原文プロンプトをすべて展開",
        "orig_collapse_all": "原文プロンプトをすべて折りたたむ",
        "orig_summary_prefix": "原文テンプレートを表示",
        "orig_caption_label": "原文キャプション",
        "glossary_label": "図の読み方メモ",
        "paren_open": "（",
        "paren_close": "）",
        "ref_link_label": "[リンク]",
        "refs_sec_title": "参考文献 (References)",
        "refs_toc_label": "参考文献 ({count})",
        "prompts_sec_title": "付録：システムプロンプト一覧",
        "prompts_toc_label": "プロンプト集 ({count})",
        "default_title": "論文精読HTML版",
        "default_brand": "Paper Reader JP",
        "default_subtitle": "オフライン完全対訳・解説版",
    },
    "ko": {
        "html_lang": "ko",
        "dir": "ltr",
        "toc_title": "목차",
        "toc_toggle": "목차 표시 / 숨기기",
        "theme_toggle": "라이트 / 다크 테마",
        "orig_expand_all": "모든 원문 프롬프트 펼치기",
        "orig_collapse_all": "모든 원문 프롬프트 접기",
        "orig_summary_prefix": "원문 템플릿 보기",
        "orig_caption_label": "원문 캡션",
        "glossary_label": "그림 해설",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[링크]",
        "refs_sec_title": "참고문헌 (References)",
        "refs_toc_label": "참고문헌 ({count})",
        "prompts_sec_title": "부록: 모듈형 시스템 프롬프트 템플릿",
        "prompts_toc_label": "프롬프트 템플릿 ({count})",
        "default_title": "논문 정독 HTML 에디션",
        "default_brand": "Paper Reader KR",
        "default_subtitle": "오프라인 완역·해설판",
    },
    "fr": {
        "html_lang": "fr",
        "dir": "ltr",
        "toc_title": "Table des matières",
        "toc_toggle": "Afficher / Masquer le plan",
        "theme_toggle": "Thème clair / sombre",
        "orig_expand_all": "Tout déplier (prompts)",
        "orig_collapse_all": "Tout replier (prompts)",
        "orig_summary_prefix": "Afficher le modèle original",
        "orig_caption_label": "Légende originale",
        "glossary_label": "Notes de lecture",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[Lien]",
        "refs_sec_title": "Références",
        "refs_toc_label": "Références ({count})",
        "prompts_sec_title": "Annexe : Modèles de prompts système",
        "prompts_toc_label": "Prompts ({count})",
        "default_title": "Édition de lecture interactive",
        "default_brand": "Paper Reader FR",
        "default_subtitle": "Édition hors ligne complète",
    },
    "de": {
        "html_lang": "de",
        "dir": "ltr",
        "toc_title": "Inhaltsverzeichnis",
        "toc_toggle": "Inhalt ein-/ausblenden",
        "theme_toggle": "Helles / Dunkles Design",
        "orig_expand_all": "Alle Original-Prompts ausklappen",
        "orig_collapse_all": "Alle Original-Prompts einklappen",
        "orig_summary_prefix": "Originalvorlage anzeigen",
        "orig_caption_label": "Originalbildunterschrift",
        "glossary_label": "Lesehinweise",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[Link]",
        "refs_sec_title": "Literaturverzeichnis",
        "refs_toc_label": "Literatur ({count})",
        "prompts_sec_title": "Anhang: Modulare System-Prompts",
        "prompts_toc_label": "Prompt-Vorlagen ({count})",
        "default_title": "Interaktive Studienausgabe",
        "default_brand": "Paper Reader DE",
        "default_subtitle": "Vollständige Offline-Ausgabe",
    },
    "es": {
        "html_lang": "es",
        "dir": "ltr",
        "toc_title": "Índice",
        "toc_toggle": "Mostrar / Ocultar índice",
        "theme_toggle": "Tema claro / oscuro",
        "orig_expand_all": "Expandir todos los prompts",
        "orig_collapse_all": "Contraer todos los prompts",
        "orig_summary_prefix": "Ver plantilla original",
        "orig_caption_label": "Leyenda original",
        "glossary_label": "Notas de lectura",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[Enlace]",
        "refs_sec_title": "Referencias",
        "refs_toc_label": "Referencias ({count})",
        "prompts_sec_title": "Apéndice: Plantillas de prompts del sistema",
        "prompts_toc_label": "Plantillas de prompts ({count})",
        "default_title": "Edición interactiva de lectura",
        "default_brand": "Paper Reader ES",
        "default_subtitle": "Edición completa sin conexión",
    },
    "pt": {
        "html_lang": "pt",
        "dir": "ltr",
        "toc_title": "Sumário",
        "toc_toggle": "Mostrar / Ocultar sumário",
        "theme_toggle": "Tema claro / escuro",
        "orig_expand_all": "Expandir todos os prompts",
        "orig_collapse_all": "Recolher todos os prompts",
        "orig_summary_prefix": "Ver modelo original",
        "orig_caption_label": "Legenda original",
        "glossary_label": "Notas de leitura",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[Link]",
        "refs_sec_title": "Referências",
        "refs_toc_label": "Referências ({count})",
        "prompts_sec_title": "Apêndice: Templates de prompts do sistema",
        "prompts_toc_label": "Prompts ({count})",
        "default_title": "Edição interativa de leitura",
        "default_brand": "Paper Reader PT",
        "default_subtitle": "Edição offline completa",
    },
    "ru": {
        "html_lang": "ru",
        "dir": "ltr",
        "toc_title": "Содержание",
        "toc_toggle": "Показать / Скрыть оглавление",
        "theme_toggle": "Светлая / Тёмная тема",
        "orig_expand_all": "Развернуть все оригиналы",
        "orig_collapse_all": "Свернуть все оригиналы",
        "orig_summary_prefix": "Показать оригинал шаблона",
        "orig_caption_label": "Оригинальная подпись",
        "glossary_label": "Пояснения к рисунку",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[Ссылка]",
        "refs_sec_title": "Список литературы",
        "refs_toc_label": "Литература ({count})",
        "prompts_sec_title": "Приложение: Системные промпты",
        "prompts_toc_label": "Шаблоны промптов ({count})",
        "default_title": "Интерактивное издание для чтения",
        "default_brand": "Paper Reader RU",
        "default_subtitle": "Автономный полный перевод",
    },
    "ar": {
        "html_lang": "ar",
        "dir": "rtl",
        "toc_title": "جدول المحتويات",
        "toc_toggle": "إظهار / إخفاء الفهرس",
        "theme_toggle": "الوضع الفاتح / الداكن",
        "orig_expand_all": "توسيع جميع النصوص الأصلية",
        "orig_collapse_all": "طي جميع النصوص الأصلية",
        "orig_summary_prefix": "عرض القالب الأصلي",
        "orig_caption_label": "التعليق الأصلي",
        "glossary_label": "ملاحظات القراءة",
        "paren_open": " (",
        "paren_close": ")",
        "ref_link_label": "[رابط]",
        "refs_sec_title": "المراجع",
        "refs_toc_label": "المراجع ({count})",
        "prompts_sec_title": "الملحق: قوالب الأوامر الأصلية",
        "prompts_toc_label": "قوالب الأوامر ({count})",
        "default_title": "نسخة قراءة تفاعلية للورقة البحثية",
        "default_brand": "Paper Reader AR",
        "default_subtitle": "نسخة كاملة تعمل دون اتصال",
    },
}

_LANG_ALIASES: dict[str, str] = {
    "zh": "zh-CN",
    "zh-cn": "zh-CN",
    "zh-hans": "zh-CN",
    "chinese": "zh-CN",
    "zh-tw": "zh-TW",
    "zh-hk": "zh-TW",
    "zh-hant": "zh-TW",
    "english": "en",
    "japanese": "ja",
    "korean": "ko",
    "french": "fr",
    "german": "de",
    "spanish": "es",
    "portuguese": "pt",
    "russian": "ru",
    "arabic": "ar",
}

_RTL_PREFIXES = ("ar", "he", "iw", "fa", "ur", "ps", "sd", "ug", "yi")


_BCP47_TAG_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8})*$")
_FRIENDLY_LANG_ALIASES: dict[str, str] = {
    "chinese": "zh-CN",
    "english": "en",
    "japanese": "ja",
    "korean": "ko",
    "french": "fr",
    "german": "de",
    "spanish": "es",
    "portuguese": "pt",
    "russian": "ru",
    "arabic": "ar",
}


# labels for the comparison view, editor notes and incomplete editions
_READING_LABELS = {
    "zh-CN": ("原文", "双语对照", "只看译文", "编者注", "翻译预览 · 尚未定稿", "速读节选"),
    "zh-TW": ("原文", "雙語對照", "只看譯文", "編者註", "翻譯預覽 · 尚未定稿", "速讀節選"),
    "en": ("Original", "Compare", "Translation only", "Editor's note", "Draft preview", "Selected excerpts"),
    "ja": ("原文", "対訳", "訳文のみ", "編者注", "翻訳プレビュー", "抜粋"),
    "ko": ("원문", "대조 보기", "번역만", "편집자 주", "번역 초안", "발췌"),
    "fr": ("Original", "Comparer", "Traduction seule", "Note de rédaction", "Brouillon", "Extraits"),
    "de": ("Original", "Vergleichen", "Nur Übersetzung", "Anmerkung", "Entwurf", "Auszüge"),
    "es": ("Original", "Comparar", "Solo traducción", "Nota editorial", "Borrador", "Extractos"),
    "pt": ("Original", "Comparar", "Só tradução", "Nota editorial", "Rascunho", "Trechos"),
    "ru": ("Оригинал", "Сравнить", "Только перевод", "Примечание", "Черновик", "Отрывки"),
    "ar": ("الأصل", "مقارنة", "الترجمة فقط", "ملاحظة المحرر", "مسودة الترجمة", "مقتطفات"),
}


def paragraph_html(block: dict, source: dict | None, ui: dict, ref_count: int = 0) -> str:
    """Plain text on both sides. Keep the source disclosure independent of prompt cards."""
    text = html.escape(block["translation"])
    if ref_count:
        def cite(match: re.Match) -> str:
            def link(number: re.Match) -> str:
                n = number[0]
                return f'<a href="#ref-{n}">{n}</a>' if len(n) <= 6 and 0 < int(n) <= ref_count else n
            return re.sub(r"[1-9][0-9]*", link, match[0])
        text = re.sub(r"\[[1-9][0-9]*(?:\s*[,–-]\s*[1-9][0-9]*)*\]", cite, text)
    note = ""
    if block.get("note"):
        note = f'<aside class="note"><strong>{html.escape(ui["editor_note"])}</strong>　{html.escape(block["note"])}</aside>'
    return (
        f'<div class="parallel" id="{html.escape(block["id"], quote=True)}">'
        f'<div class="translated"><p>{text}</p>{source_note(source)}</div>'
        f'<details class="parallel-source"><summary>{html.escape(ui["original"])}</summary>'
        f'<pre dir="auto" class="orig-pre">{html.escape(block["original"])}</pre></details>'
        f'{note}</div>'
    )


def resolve_ui_strings(target_lang: str = "zh-CN", ui_labels: dict[str, str] | None = None) -> dict[str, str]:
    """Return localized UI chrome labels for target_lang while preserving valid BCP-47 html_lang tags."""
    raw = (target_lang or "zh-CN").strip()
    norm = raw.lower().replace("_", "-")
    parts = [p for p in norm.split("-") if p]
    primary = parts[0] if parts else "zh"

    canonical = _LANG_ALIASES.get(norm)
    if canonical is None:
        if primary == "zh":
            subtags = parts[1:]
            # Explicit script subtag (Hans / Hant) takes precedence over region (TW / HK / MO / CN).
            if "hans" in subtags:
                canonical = "zh-CN"
            elif "hant" in subtags:
                canonical = "zh-TW"
            elif any(p in ("tw", "hk", "mo") for p in subtags):
                canonical = "zh-TW"
            else:
                canonical = "zh-CN"
        elif raw in UI_LOCALES:
            canonical = raw
        else:
            canonical = _LANG_ALIASES.get(primary) or (primary if primary in UI_LOCALES else "")

    base = dict(UI_LOCALES[canonical]) if canonical else dict(UI_LOCALES["en"])
    labels = _READING_LABELS.get(canonical, _READING_LABELS["en"])
    base.update(zip(("original", "compare", "translation_only", "editor_note", "draft_preview", "quick"), labels))
    if norm in _FRIENDLY_LANG_ALIASES:
        base["html_lang"] = _FRIENDLY_LANG_ALIASES[norm]
    elif raw and _BCP47_TAG_RE.fullmatch(raw.replace("_", "-")):
        # Preserve specific BCP-47 tags such as zh-Hant-TW, en-GB, or en-US-u-ca-gregory.
        base["html_lang"] = raw.replace("_", "-")
    elif not canonical and raw:
        base["html_lang"] = raw
    if not canonical and raw:
        base["dir"] = "rtl" if primary in _RTL_PREFIXES else "ltr"
    if ui_labels:
        for k, v in ui_labels.items():
            if isinstance(v, str):
                base[k] = v
    return base


def prompt_card_html(
    pid: str,
    title_zh: str,
    badge: str,
    summary_zh: str,
    orig_text: str,
    orig_cap: str = "",
    target_lang: str = "zh-CN",
    ui_labels: dict[str, str] | None = None,
) -> str:
    ui = resolve_ui_strings(target_lang, ui_labels)
    cap_txt = f"{ui['paren_open']}{html.escape(orig_cap)}{ui['paren_close']}" if orig_cap else ""
    return (
        f'<div class="prompt-card" id="{html.escape(pid, quote=True)}">\n'
        f'  <div class="prompt-hdr">\n'
        f'    <span class="prompt-title">{title_zh}</span>\n'
        f'    <span class="prompt-cond">{html.escape(badge)}</span>\n'
        f'  </div>\n'
        f'  <div class="prompt-zh">{summary_zh}</div>\n'
        f'  <details class="orig-toggle">\n'
        f'    <summary>{html.escape(ui["orig_summary_prefix"])}{cap_txt}</summary>\n'
        f'    <pre class="orig-pre">{html.escape(orig_text)}</pre>\n'
        f'  </details>\n'
        f'</div>'
    )


def _is_safe_href(url: str) -> bool:
    """Allow only safe external link schemes (http, https, mailto) without embedded credentials."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    if parts.scheme in ("http", "https"):
        return bool(parts.hostname) and parts.username is None and parts.password is None
    if parts.scheme == "mailto":
        return bool(parts.path)
    return False


_TRAILING_URL_PUNCT = set(".,;:!?，。；：！？、》】」』\"'`“”‘’")
_DELIM_CLOSE_TO_OPEN = {")": "(", "）": "（", "]": "[", "}": "{"}


def _trim_unbalanced_delims(raw: str) -> tuple[str, str]:
    """Truncate a bare URL token at the first unmatched closing bracket/paren (handles tight CJK prose after `）`)."""
    counts = {o: 0 for o in _DELIM_CLOSE_TO_OPEN.values()}
    for idx, ch in enumerate(raw):
        if ch in counts:
            counts[ch] += 1
        elif ch in _DELIM_CLOSE_TO_OPEN:
            op = _DELIM_CLOSE_TO_OPEN[ch]
            if counts[op] > 0:
                counts[op] -= 1
            else:
                return raw[:idx], raw[idx:]
    return raw, ""


def _linkify_raw_text(raw_text: str) -> str:
    """Linkify bare http(s) URLs in raw text before escaping once, preserving IPv6 brackets, internal apostrophes, path colons, and balanced ASCII/full-width parens."""
    # Keep `）` and `：` inside the candidate match so balanced internal full-width parens (`/词（注）/next`)
    # and MediaWiki/CJK path colons (`/wiki/专题：研究/附录`) remain intact, while trailing `：` and
    # unmatched closing delimiters are stripped cleanly afterwards.
    url_re = re.compile(r"https?://[^\s<>\"`“”‘’》】」』，。；！？、]+", re.IGNORECASE)
    out: list[str] = []
    pos = 0
    for m in url_re.finditer(raw_text):
        out.append(html.escape(raw_text[pos:m.start()]))
        raw, trail = _trim_unbalanced_delims(m.group(0))
        while raw:
            last = raw[-1]
            if last in _TRAILING_URL_PUNCT:
                trail = last + trail
                raw = raw[:-1]
            elif last == ")" and raw.count(")") > raw.count("("):
                trail = ")" + trail
                raw = raw[:-1]
            elif last == "）" and raw.count("）") > raw.count("（"):
                trail = "）" + trail
                raw = raw[:-1]
            elif last == "]" and raw.count("]") > raw.count("["):
                trail = "]" + trail
                raw = raw[:-1]
            elif last == "}" and raw.count("}") > raw.count("{"):
                trail = "}" + trail
                raw = raw[:-1]
            else:
                break
        if raw and _is_safe_href(raw):
            href_esc = html.escape(raw, quote=True)
            txt_esc = html.escape(raw)
            out.append(f'<a href="{href_esc}" target="_blank" rel="noopener noreferrer">{txt_esc}</a>{html.escape(trail)}')
        else:
            out.append(html.escape(m.group(0)))
        pos = m.end()
    out.append(html.escape(raw_text[pos:]))
    return "".join(out)


def build_references_html(
    refs: list[dict],
    target_lang: str = "zh-CN",
    ui_labels: dict[str, str] | None = None,
) -> str:
    """Render hyperlinked references list with stable #ref-N anchors and arXiv auto-linking."""
    ui = resolve_ui_strings(target_lang, ui_labels)
    link_lbl = html.escape(ui["ref_link_label"])
    arxiv_re = re.compile(r"arXiv:(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)

    items: list[str] = []
    for idx, r in enumerate(refs, start=1):
        raw_text = r["text"]
        uris = [u.strip() for u in (r.get("uris") or []) if isinstance(u, str) and _is_safe_href(u)]
        m_arxiv = arxiv_re.search(raw_text)
        if m_arxiv:
            arxiv_url = f"https://arxiv.org/abs/{m_arxiv.group(1)}"
            if arxiv_url not in uris:
                uris.append(arxiv_url)
        links = [
            f' <a href="{html.escape(u, quote=True)}" target="_blank" rel="noopener noreferrer">{link_lbl}</a>'
            for u in uris
        ]
        txt = html.escape(raw_text) if links else _linkify_raw_text(raw_text)
        items.append(f'<li id="ref-{idx}">{txt}{"".join(links)}</li>')
    return '<ol class="ref-list">\n' + "\n".join(items) + "\n</ol>"


def build_topbar_js(
    storage_prefix: str,
    orig_count: int = 0,
    target_lang: str = "zh-CN",
    ui_labels: dict[str, str] | None = None,
) -> str:
    ui = resolve_ui_strings(target_lang, ui_labels)
    template = r"""(function() {
  var root = document.documentElement;
  var themeBtn = document.querySelector('.top-actions button#theme-toggle');
  var origBtn = __ORIG_COUNT__ > 0 ? document.querySelector('.top-actions button#toggle-orig') : null;
  var tocBtn = document.querySelector('.top-actions button#toc-toggle');
  var allOrigOpen = false;
  var THEME_KEY = __THEME_KEY__;
  var TOC_KEY = __TOC_KEY__;
  var EXPAND_LBL = __EXPAND_LBL__;
  var COLLAPSE_LBL = __COLLAPSE_LBL__;

  function getStore(k) {
    try { return window.localStorage.getItem(k); } catch (e) { return null; }
  }
  function setStore(k, v) {
    try { window.localStorage.setItem(k, v); } catch (e) {}
  }

  if (getStore(THEME_KEY) === 'dark') {
    root.setAttribute('data-theme', 'dark');
  }
  if (getStore(TOC_KEY) === '1') {
    document.body.classList.add('toc-collapsed');
  }
  if (themeBtn) {
    themeBtn.addEventListener('click', function() {
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      if (next === 'dark') root.setAttribute('data-theme', 'dark');
      else root.removeAttribute('data-theme');
      setStore(THEME_KEY, next);
    });
  }
  if (tocBtn) {
    tocBtn.addEventListener('click', function() {
      var c = document.body.classList.toggle('toc-collapsed');
      setStore(TOC_KEY, c ? '1' : '0');
    });
  }
  if (origBtn) {
    origBtn.addEventListener('click', function() {
      allOrigOpen = !allOrigOpen;
      var els = document.querySelectorAll('details.orig-toggle');
      for (var i = 0; i < els.length; i++) els[i].open = allOrigOpen;
      origBtn.textContent = (allOrigOpen ? COLLAPSE_LBL : EXPAND_LBL) + __CNT_SFX__;
    });
  }
  var compare = document.getElementById('toggle-parallel');
  if (compare) {
    var sources = document.querySelectorAll('details.parallel-source');
    function updateCompare() {
      var all = !document.querySelector('details.parallel-source:not([open])');
      compare.textContent = all ? compare.dataset.hide : compare.dataset.show;
      compare.setAttribute('aria-pressed', String(all));
    }
    compare.addEventListener('click', function() {
      var open = !!document.querySelector('details.parallel-source:not([open])');
      for (var i = 0; i < sources.length; i++) sources[i].open = open;
      updateCompare();
    });
    document.addEventListener('toggle', function(e) {
      if (e.target.matches('details.parallel-source')) updateCompare();
    }, true);
  }
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll('.toc-list a'));
  var targets = tocLinks.map(function(a) {
    var href = a.getAttribute('href') || '';
    return href.indexOf('#') === 0 ? document.getElementById(href.slice(1)) : null;
  }).filter(Boolean);
  if ('IntersectionObserver' in window && targets.length > 0) {
    var io = new IntersectionObserver(function(entries) {
      entries.forEach(function(e) {
        if (e.isIntersecting) {
          var id = e.target.id;
          tocLinks.forEach(function(a) {
            a.classList.toggle('active', a.getAttribute('href') === '#' + id);
          });
        }
      });
    }, { rootMargin: '-15% 0px -75% 0px' });
    targets.forEach(function(el) { io.observe(el); });
  }
})();"""
    sfx = f" ({orig_count})" if orig_count > 0 else ""
    return (
        template.replace("__ORIG_COUNT__", str(int(orig_count)))
        .replace("__THEME_KEY__", json.dumps(f"{storage_prefix}_theme"))
        .replace("__TOC_KEY__", json.dumps(f"{storage_prefix}_toc_collapsed"))
        .replace("__EXPAND_LBL__", json.dumps(ui["orig_expand_all"], ensure_ascii=False))
        .replace("__COLLAPSE_LBL__", json.dumps(ui["orig_collapse_all"], ensure_ascii=False))
        .replace("__CNT_SFX__", json.dumps(sfx))
    )


def render_document(
    title: str,
    brand: str,
    subtitle: str,
    toc_html: str,
    sections_html: str,
    storage_prefix: str = "paper",
    orig_count: int = 0,
    extra_css: str = "",
    target_lang: str = "zh-CN",
    ui_labels: dict[str, str] | None = None,
) -> str:
    """Assemble full offline HTML document safely with zero Python string-format collisions."""
    ui = resolve_ui_strings(target_lang, ui_labels)
    orig_btn_html = (
        f'<button type="button" class="btn" id="toggle-orig">{html.escape(ui["orig_expand_all"])} ({orig_count})</button>'
        if orig_count > 0
        else ""
    )
    if 'class="parallel-source"' in sections_html:
        show = html.escape(ui["compare"], quote=True)
        hide = html.escape(ui["translation_only"], quote=True)
        orig_btn_html = (f'<button type="button" class="btn" id="toggle-parallel" aria-pressed="false" '
                         f'data-show="{show}" data-hide="{hide}">{show}</button>' + orig_btn_html)
    dir_attr = f' dir="{html.escape(ui["dir"], quote=True)}"' if ui.get("dir") == "rtl" else ""
    tpl = """<!DOCTYPE html>
<html lang="__LANG__"__DIR_ATTR__>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta http-equiv="Content-Security-Policy" content="__CSP__">
<title>__TITLE__</title>
<style>
__CSS__
</style>
</head>
<body>
<div class="topbar">
  <div class="brand">
    <span>__BRAND__</span>
    <span class="brand-sub">__SUB__</span>
  </div>
  <div class="top-actions">
    <button type="button" class="btn" id="toc-toggle">__TOC_TOGGLE__</button>
    __ORIG_BTN__
    <button type="button" class="btn" id="theme-toggle">__THEME_TOGGLE__</button>
  </div>
</div>
<div class="layout">
  <aside class="sidebar">
    <div class="toc-title">__TOC_TITLE__</div>
    __TOC__
  </aside>
  <main class="main">
    __MAIN__
  </main>
</div>
<script>
__JS__
</script>
</body>
</html>"""
    # Only replace placeholders in the template, never in the paper or its original text.
    fields = {
        "LANG": html.escape(ui["html_lang"], quote=True),
        "DIR_ATTR": dir_attr,
        "CSP": CSP_POLICY,
        "TITLE": html.escape(title),
        "BRAND": html.escape(brand),
        "SUB": html.escape(subtitle),
        "TOC_TOGGLE": html.escape(ui["toc_toggle"]),
        "ORIG_BTN": orig_btn_html,
        "THEME_TOGGLE": html.escape(ui["theme_toggle"]),
        "TOC_TITLE": html.escape(ui["toc_title"]),
        "CSS": CSS + ("\n" + extra_css if extra_css else ""),
        "TOC": toc_html,
        "JS": build_topbar_js(storage_prefix, orig_count, target_lang=target_lang, ui_labels=ui_labels),
        "MAIN": sections_html,
    }
    return re.sub(r"__([A-Z_]+?)__", lambda match: fields[match[1]], tpl)
