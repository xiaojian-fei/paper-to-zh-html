#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Starter build script skeleton using scripts/html_theme.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT))

from scripts.html_theme import (
    load_b64_dir,
    fig_html,
    wrap_tbl,
    prompt_card_html,
    build_references_html,
    eq_row,
    render_document,
)


def main() -> None:
    target_lang = "zh-CN"  # Supports "zh-CN" (default), "en", "ja", "ko", "fr", "de", "es", "pt", "ru", "ar", etc.
    figs_dir = Path("/tmp/paper_work/figs")
    refs_json = Path("/tmp/paper_work/refs.json")
    prompts_json = Path("/tmp/paper_work/prompts.json")
    out_html = Path("/tmp/paper_work/PAPER_ZH.html")

    b64 = load_b64_dir(figs_dir)
    refs = json.loads(refs_json.read_text(encoding="utf-8")) if refs_json.exists() else []
    prompts = json.loads(prompts_json.read_text(encoding="utf-8")) if prompts_json.exists() else {}

    toc_html = """<ul class="toc-list">
  <li><a href="#sec-abstract">摘要</a></li>
  <li><a href="#sec-1">1. 引言</a></li>
  <li><a href="#sec-refs">参考文献</a></li>
  <li><a href="#sec-app">附录：系统提示</a></li>
</ul>"""

    fig1_block = fig_html(
        b64, "figure_1", "fig-1",
        "<strong>图 1 (Figure 1)：</strong>在此填写忠实完整的中文图注。",
        "<strong>看图要点：</strong>在此填写面向初学者的通俗解释。",
    ) if "figure_1" in b64 else ""

    prompt_cards = "\n".join(
        prompt_card_html(
            pid=k.lower().replace(" ", "-").replace(".", "-"),
            title_zh=f"{k}：中文标题",
            badge=f"p.{v.get('page', '?')}",
            summary_zh="此处提炼该系统提示的作用、适用角色与关键约束。",
            orig_text=v.get("text", ""),
            orig_cap=v.get("caption", k),
            target_lang=target_lang,
        )
        for k, v in prompts.items()
    )

    sections_html = f"""
<header class="paper-hero" id="top">
  <div class="badges"><span class="badge">arXiv:XXXX.XXXXX</span><span class="badge">论文精读中文版</span></div>
  <h1 class="paper-title-zh">论文中文主标题</h1>
  <div class="paper-title-en">Original English Title</div>
  <div class="authors"><strong>作者：</strong>Author A, Author B</div>
</header>

<section class="sec" id="sec-abstract">
  <h2 class="sec-h">摘要 (Abstract)</h2>
  <p>完整翻译摘要正文。</p>
  {fig1_block}
</section>

<section class="sec" id="sec-1">
  <h2 class="sec-h">1. 引言 (Introduction)</h2>
  <p>正文内容与数学公式示例：</p>
  {eq_row("Score = TP / (TP + FP)", "1")}
</section>

<section class="sec" id="sec-refs">
  <h2 class="sec-h">参考文献 (References)</h2>
  {build_references_html(refs, target_lang=target_lang)}
</section>

<section class="sec" id="sec-app">
  <h2 class="sec-h">附录：系统提示词模板</h2>
  {prompt_cards}
</section>
"""

    final_html = render_document(
        title="论文中文精读版",
        brand="Paper ZH Reader",
        subtitle="完整离线精读版",
        toc_html=toc_html,
        sections_html=sections_html,
        storage_prefix="paper_demo",
        orig_count=len(prompts),
        target_lang=target_lang,
    )
    out_html.write_text(final_html, encoding="utf-8")
    print(f"Wrote {out_html} ({out_html.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
