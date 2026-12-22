#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Starter custom builder template for the full repository (requires scripts/html_theme.py).

Note: The sample body prose below is Simplified Chinese; changing --target-lang localizes
UI chrome (toolbar, TOC heading, reference links, prompt toggles) while you supply body prose
in your chosen target language.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))

try:
    from scripts.html_theme import (
        build_references_html,
        eq_row,
        fig_html,
        load_b64_dir,
        prompt_card_html,
        render_document,
    )
except ImportError:
    from paper_to_zh_html.html_theme import (  # type: ignore
        build_references_html,
        eq_row,
        fig_html,
        load_b64_dir,
        prompt_card_html,
        render_document,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="Build a custom offline interactive HTML reading edition.")
    ap.add_argument("--figs-dir", required=True, type=Path, help="Directory of verified figure PNG/JPEG/WebP crops")
    ap.add_argument("--refs-json", type=Path, default=None, help="Optional refs.json from extract_tables_and_boxes.py")
    ap.add_argument("--prompts-json", type=Path, default=None, help="Optional prompts.json from extract_tables_and_boxes.py")
    ap.add_argument("--out", required=True, type=Path, help="Destination .html file path")
    ap.add_argument("--target-lang", default="zh-CN", help="Target BCP-47 language tag (default: zh-CN)")
    args = ap.parse_args()

    target_lang = args.target_lang
    b64 = load_b64_dir(args.figs_dir.resolve()) if args.figs_dir.exists() else {}
    refs = json.loads(args.refs_json.read_text(encoding="utf-8")) if args.refs_json and args.refs_json.exists() else []
    prompts = json.loads(args.prompts_json.read_text(encoding="utf-8")) if args.prompts_json and args.prompts_json.exists() else {}

    used_ids: set[str] = {"top", "sec-abstract", "sec-1", "sec-refs", "sec-app", "fig-1"}
    used_ids.update(f"ref-{i}" for i in range(1, len(refs) + 1))

    def alloc_id(raw_key: str, idx: int) -> str:
        base = re.sub(r"[^a-z0-9_-]+", "-", raw_key.lower()).strip("-") or f"prompt-{idx}"
        if not base[0].isalpha():
            base = f"prompt-{base}"
        cand, n = base, 2
        while cand in used_ids:
            cand = f"{base}-{n}"
            n += 1
        used_ids.add(cand)
        return cand

    toc_html = """<ul class="toc-list">
  <li><a href="#sec-abstract">摘要</a></li>
  <li><a href="#sec-1">1. 引言</a></li>
  <li><a href="#sec-refs">参考文献</a></li>
  <li><a href="#sec-app">附录：系统提示</a></li>
</ul>"""

    fig1_block = fig_html(
        b64, "figure_1", "fig-1",
        "<strong>图 1 (Figure 1)：</strong>在此填写忠实完整的图注（Replace with full faithful caption）。",
        "<strong>看图要点：</strong>在此填写面向初学者的通俗解释（Replace with learner-friendly reading notes）。",
    ) if "figure_1" in b64 else ""

    prompt_cards_list: list[str] = []
    for idx, (k, v) in enumerate(prompts.items(), start=1):
        if not isinstance(v, dict) or "error" in v:
            continue
        pid = alloc_id(k, idx)
        prompt_cards_list.append(
            prompt_card_html(
                pid=pid,
                title_zh=f"{v.get('label', k)}：提示词标题 (Prompt Title)",
                badge=f"p.{v.get('page', '?')}",
                summary_zh="此处提炼该系统提示的作用、适用角色与关键约束（Summarize role, triggers, and rules）。",
                orig_text=v.get("text", ""),
                orig_cap=v.get("caption", k),
                target_lang=target_lang,
            )
        )
    prompt_cards = "\n".join(prompt_cards_list)

    sections_html = f"""
<header class="paper-hero" id="top">
  <div class="badges"><span class="badge">arXiv:XXXX.XXXXX</span><span class="badge">论文精读版</span></div>
  <h1 class="paper-title-zh">论文主标题</h1>
  <div class="paper-title-en">Original Paper Title</div>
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
        orig_count=len(prompt_cards_list),
        target_lang=target_lang,
    )
    out_html = args.out.resolve()
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(final_html, encoding="utf-8")
    print(f"Wrote {out_html} ({out_html.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
