# -*- coding: utf-8 -*-
"""Step 4 shared library: Offline CSS, strict CSP, vanilla JS controls, and reusable HTML component builders."""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path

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
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: "Noto Sans SC", "PingFang SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.72;
  font-size: 16px;
}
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
.toc-sub { padding-left: 14px; font-size: 12.8px; }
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
p { margin: 10px 0; text-align: justify; }
ul, ol { margin: 8px 0 12px 22px; }
li { margin: 5px 0; }
.note, .warn-box, .callout-box {
  border-radius: 8px; padding: 13px 16px; margin: 14px 0; font-size: 14.8px; line-height: 1.68;
}
.note { background: var(--note-bg); border-left: 4px solid var(--note-border); }
.warn-box { background: var(--warn-bg); border-left: 4px solid var(--warn-border); }
.callout-box { background: var(--callout-bg); border-left: 4px solid var(--callout-border); }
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
  background: var(--note-bg); border-left: 3px solid var(--note-border); font-size: 14px;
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


def load_b64_dir(figs_dir: Path, skip_prefix: str = "_verify") -> dict[str, str]:
    """Encode all PNG assets inside figs_dir as base64 data URIs (keyed by filename stem)."""
    out: dict[str, str] = {}
    for p in sorted(figs_dir.glob("*.png")):
        if skip_prefix and p.name.startswith(skip_prefix):
            continue
        out[p.stem] = "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
    return out


def ico_img(b64: dict[str, str], name: str, alt: str = "", cls: str = "ico") -> str:
    a = html.escape(alt, quote=True)
    return f'<img class="{cls}" src="{b64[name]}" alt="{a}" title="{a}">'


def fig_html(b64: dict[str, str], key: str, fid: str, cap_zh: str, glossary_zh: str = "", max_w: str = "100%") -> str:
    glo = f'<div class="fig-glossary">{glossary_zh}</div>' if glossary_zh else ""
    return (
        f'<figure class="fig-box" id="{html.escape(fid, quote=True)}">\n'
        f'  <div class="fig-frame"><img src="{b64[key]}" alt="{html.escape(fid, quote=True)}" style="max-width:{max_w};"></div>\n'
        f'  <figcaption class="fig-cap">{cap_zh}</figcaption>\n'
        f'  {glo}\n'
        f'</figure>'
    )


def wrap_tbl(tid: str, caption_zh: str, table_inner: str, note_html: str = "") -> str:
    n = f'<div class="tbl-note">{note_html}</div>' if note_html else ""
    return (
        f'<div class="table-wrap" id="{html.escape(tid, quote=True)}">\n'
        f'  <div class="tbl-cap">{caption_zh}</div>\n'
        f'  <table class="paper-table">\n{table_inner}\n  </table>\n'
        f'  {n}\n'
        f'</div>'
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


def eq_row(formula_html: str, eq_num: str) -> str:
    return f'<div class="eq-row"><span>{formula_html}</span><span class="eq-num">({html.escape(eq_num)})</span></div>'


def prompt_card_html(pid: str, title_zh: str, badge: str, summary_zh: str, orig_text: str, orig_cap: str = "") -> str:
    cap_txt = f"（{html.escape(orig_cap)}）" if orig_cap else ""
    return (
        f'<div class="prompt-card" id="{html.escape(pid, quote=True)}">\n'
        f'  <div class="prompt-hdr">\n'
        f'    <span class="prompt-title">{title_zh}</span>\n'
        f'    <span class="prompt-cond">{html.escape(badge)}</span>\n'
        f'  </div>\n'
        f'  <div class="prompt-zh">{summary_zh}</div>\n'
        f'  <details class="orig-toggle">\n'
        f'    <summary>展开原文英文模板{cap_txt}</summary>\n'
        f'    <pre class="orig-pre">{html.escape(orig_text)}</pre>\n'
        f'  </details>\n'
        f'</div>'
    )


def build_references_html(refs: list[dict]) -> str:
    """Render hyperlinked references list from [{text, uris}, ...]."""
    url_re = re.compile(r"https?://[^\s<>\"]+")
    items: list[str] = []
    for r in refs:
        txt = html.escape(r["text"])
        links = [
            f' <a href="{html.escape(u, quote=True)}" target="_blank" rel="noopener noreferrer">[链接]</a>'
            for u in r.get("uris", [])
        ]
        if not links:
            txt = url_re.sub(
                lambda m: f'<a href="{m.group(0)}" target="_blank" rel="noopener noreferrer">{m.group(0)}</a>',
                txt,
            )
        items.append(f'<li>{txt}{"".join(links)}</li>')
    return '<ol class="ref-list">\n' + "\n".join(items) + "\n</ol>"


def build_topbar_js(storage_prefix: str, orig_count: int = 0) -> str:
    template = r"""(function() {
  var root = document.documentElement;
  var themeBtn = document.getElementById('theme-toggle');
  var origBtn = document.getElementById('toggle-orig');
  var tocBtn = document.getElementById('toc-toggle');
  var allOrigOpen = false;
  var THEME_KEY = '__PREFIX___theme';
  var TOC_KEY = '__PREFIX___toc_collapsed';

  if (localStorage.getItem(THEME_KEY) === 'dark') {
    root.setAttribute('data-theme', 'dark');
  }
  if (localStorage.getItem(TOC_KEY) === '1') {
    document.body.classList.add('toc-collapsed');
  }
  if (themeBtn) {
    themeBtn.addEventListener('click', function() {
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      if (next === 'dark') root.setAttribute('data-theme', 'dark');
      else root.removeAttribute('data-theme');
      localStorage.setItem(THEME_KEY, next);
    });
  }
  if (tocBtn) {
    tocBtn.addEventListener('click', function() {
      var c = document.body.classList.toggle('toc-collapsed');
      localStorage.setItem(TOC_KEY, c ? '1' : '0');
    });
  }
  if (origBtn) {
    origBtn.addEventListener('click', function() {
      allOrigOpen = !allOrigOpen;
      var els = document.querySelectorAll('details.orig-toggle');
      for (var i = 0; i < els.length; i++) els[i].open = allOrigOpen;
      origBtn.textContent = (allOrigOpen ? '收起全部英文原提示' : '展开全部英文原提示') + '__CNT_SFX__';
    });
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
    return template.replace("__PREFIX__", storage_prefix).replace("__CNT_SFX__", sfx)


def render_document(
    title: str,
    brand: str,
    subtitle: str,
    toc_html: str,
    sections_html: str,
    storage_prefix: str = "paper",
    orig_count: int = 0,
    extra_css: str = "",
) -> str:
    """Assemble full offline HTML document safely with zero Python string-format collisions."""
    orig_btn_html = (
        f'<button type="button" class="btn" id="toggle-orig">展开全部英文原提示 ({orig_count})</button>'
        if orig_count > 0
        else ""
    )
    tpl = """<!DOCTYPE html>
<html lang="zh-CN">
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
    <button type="button" class="btn" id="toc-toggle">显示 / 隐藏目录</button>
    __ORIG_BTN__
    <button type="button" class="btn" id="theme-toggle">浅色 / 深色主题</button>
  </div>
</div>
<div class="layout">
  <aside class="sidebar">
    <div class="toc-title">全篇导航目录</div>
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
    return (
        tpl.replace("__CSP__", CSP_POLICY)
        .replace("__TITLE__", html.escape(title))
        .replace("__BRAND__", html.escape(brand))
        .replace("__SUB__", html.escape(subtitle))
        .replace("__ORIG_BTN__", orig_btn_html)
        .replace("__CSS__", CSS + ("\n" + extra_css if extra_css else ""))
        .replace("__TOC__", toc_html)
        .replace("__MAIN__", sections_html)
        .replace("__JS__", build_topbar_js(storage_prefix, orig_count))
    )
