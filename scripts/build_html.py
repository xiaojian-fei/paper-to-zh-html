#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 4: Structured JSON spec builder for offline interactive HTML reading editions."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

if __package__:
    from .audit_html import audit_report
    from .html_theme import (
        build_references_html,
        eq_row,
        fig_html,
        load_b64_dir_with_paths,
        prompt_card_html,
        paragraph_html,
        render_document,
        resolve_ui_strings,
        wrap_tbl,
    )
    from .source_notes import anchor_id, review_item, source_note, translation_flags
else:
    _SCRIPT_DIR = Path(__file__).resolve().parent
    if str(_SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(_SCRIPT_DIR))
    from audit_html import audit_report  # type: ignore
    from html_theme import (  # type: ignore
        build_references_html,
        eq_row,
        fig_html,
        load_b64_dir_with_paths,
        prompt_card_html,
        paragraph_html,
        render_document,
        resolve_ui_strings,
        wrap_tbl,
    )
    from source_notes import anchor_id, review_item, source_note, translation_flags  # type: ignore


def _load_json_or_die(path: Path) -> Any:
    if not path.exists():
        sys.stderr.write(f"ERROR: File not found: {path}\n")
        raise SystemExit(2)
    return json.loads(path.read_text(encoding="utf-8"))


def _paths_collide(a: Path, b: Path) -> bool:
    if a == b:
        return True
    if a.exists() and b.exists():
        try:
            return os.path.samefile(a, b)
        except OSError:
            return False
    return False


def _assert_no_output_collision(out_html: Path, review_path: Path | None, input_paths: set[Path]) -> None:
    for inp in input_paths:
        if _paths_collide(out_html, inp):
            raise ValueError(f"Output HTML path collides with an input file: {out_html} == {inp}")
    if review_path is not None:
        if _paths_collide(review_path, out_html):
            raise ValueError(f"Review output path collides with HTML output file: {review_path}")
        for inp in input_paths:
            if _paths_collide(review_path, inp):
                raise ValueError(f"Review output path collides with an input file: {review_path} == {inp}")


def _prepare_draft(spec: dict, root: Path, inputs: set[Path], lang: str, preview: bool) -> tuple[list, dict, dict]:
    """Join editable translations to the frozen PDF inventory by ID, in source order."""
    meta = spec["draft"]
    mode = meta["mode"]
    if mode not in ("quick", "full", "deep") or lang != meta["target_lang"]:
        raise ValueError("Bad draft mode or target language mismatch")
    manifest = meta["sources"]
    if not manifest or list(manifest) != [entry["id"] for entry in spec["sections"]]:
        raise ValueError("Section inventory changed. Restore the original section list and order.")
    glossary = root / "glossary.json"
    inputs.add(glossary)
    terms = _load_json_or_die(glossary)["terms"]
    if not isinstance(terms, dict) or any(not k.strip() or not isinstance(v, str) or not v.strip()
                                          for k, v in terms.items()):
        raise ValueError("glossary.json terms must map nonempty strings to preferred translations")
    report = {"mode": mode, "preview": preview, "total": 0, "pending": 0, "sections": [],
              "artifacts": {}, "covered_by": {}, "structured": 0, "translated": 0}
    sections = []
    source_rows = {}
    paragraphs = {}
    for entry in spec["sections"]:
        sid = anchor_id(entry["id"])
        source_file = root / "original" / f"{sid}.json"
        inputs.add(source_file)
        data = source_file.read_bytes()
        if hashlib.sha256(data).hexdigest() != manifest[sid]:
            raise ValueError(f"Original changed: {source_file}. Restore the original before resuming.")
        rows = json.loads(data)["rows"]
        fragment = _load_json_or_die((root / Path(entry["file"]).expanduser()).resolve())
        values = fragment["translations"]
        if fragment.get("id") != sid or set(values) != {row["id"] for row in rows}:
            raise ValueError(f"{sid}: translation IDs do not match source. Leave unfinished values empty.")
        title = fragment.get("title") or entry.get("heading") or f"PDF · p. {rows[0]['page']}"
        blocks = []
        pending = []
        for row in rows:
            pid = anchor_id(row["id"])
            if pid in source_rows:
                raise ValueError(f"Duplicate original: {pid}")
            source_rows[pid] = row
            val = values[pid]
            if isinstance(val, str):
                val = {"text": val}
            if not isinstance(val, dict) or len(val.keys() & {"text", "artifact", "covered_by", "blocks"}) != 1:
                raise ValueError(f"{pid}: use a translation, artifact, covered_by or blocks")
            if "artifact" in val:
                if val["artifact"] not in ("page_number", "running_header", "running_footer"):
                    raise ValueError(f"{pid}: invalid layout artifact")
                report["artifacts"][pid] = val["artifact"]
            elif "covered_by" in val:
                report["covered_by"][pid] = anchor_id(val["covered_by"])
            elif "blocks" in val:
                if not isinstance(val["blocks"], list) or not val["blocks"]:
                    raise ValueError(f"{pid}: expected non-empty replacement blocks")
                for obj in val["blocks"]:
                    if obj.get("type") not in ("figure", "table", "eq", "html"):
                        raise ValueError(f"{pid}: invalid replacement block")
                    if obj["type"] == "html" and not obj["content"].strip():
                        raise ValueError(f"{pid}: empty replacement")
                    blocks.append({"source": {"page": row["page"]}, **obj})
                report["structured"] += 1
            elif not val["text"].strip():
                pending.append(pid)
            else:
                report["translated"] += 1
                if row["kind"] == "heading":
                    title = val["text"]
                else:
                    paragraphs[pid] = {
                        "type": "paragraph", "id": pid, "source": {"page": row["page"]},
                        "original": row["text"], "translation": val["text"], "note": val.get("note", ""),
                    }
                    blocks.append(paragraphs[pid])
        report["total"] += len(rows)
        report["pending"] += len(pending)
        report["sections"].append({"id": sid, "total": len(rows), "pending": pending})
        if blocks:
            sections.append({"id": sid, "title": html.escape(title), "blocks": blocks})
    # A continuation after a page break may be separated by figure labels or footnotes.
    # Keep both original pieces together for comparison, revision tracking and numeric checks.
    for pid, target in report["covered_by"].items():
        if target in paragraphs:
            if int(pid[1:]) <= int(target[1:]):
                raise ValueError(f"{pid}: a continuation must point to an earlier paragraph")
            block = paragraphs[target]
            row = source_rows[pid]
            block["original"] += "\n" + row["text"]
            if row["page"] != block["source"]["page"]:
                block["source"]["end_page"] = row["page"]
    if not preview and report["pending"] and mode != "quick":
        first = next(s for s in report["sections"] if s["pending"])
        raise ValueError(f"{report['pending']} untranslated units, starting at {first['id']}/{first['pending'][0]}. "
                         "Fill the missing translations or use --preview for a partial build.")
    return sections, report, terms


def build_html_from_json(args: dict[str, Any]) -> dict[str, Any]:
    """Assemble a standalone CSP-safe offline reading edition HTML from a structured JSON spec in any target language."""
    spec_path = Path(args["spec_path"]).expanduser().resolve()
    out_html = Path(args["out_html"]).expanduser().resolve()
    spec = _load_json_or_die(spec_path)

    def spec_file(value: str | None) -> Path | None:
        return (spec_path.parent / Path(value).expanduser()).resolve() if value else None

    review_path = spec_file(args.get("review_out")) if args.get("review_out") else None
    input_paths: set[Path] = {spec_path}

    defaults = spec.get("source") or {}
    review_status_path = spec_file(spec.get("review_status_file"))
    if review_status_path is not None:
        input_paths.add(review_status_path)
    reviewed = _load_json_or_die(review_status_path) if review_status_path else {}

    refs_json = spec_file(spec.get("refs_json"))
    if refs_json is not None:
        input_paths.add(refs_json)
    prompts_json = spec_file(spec.get("prompts_json"))
    if prompts_json is not None:
        input_paths.add(prompts_json)

    for entry in spec.get("sections", []):
        if isinstance(entry, dict) and entry.get("file"):
            sec_path = spec_file(entry["file"])
            if sec_path is not None:
                input_paths.add(sec_path)

    target_lang = str(args.get("target_lang") or spec.get("target_lang") or "zh-CN")
    sections = spec.get("sections", [])
    preview = bool(args.get("preview"))
    progress = None
    terms = {}
    hints = {}
    if "draft" in spec:
        sections, progress, terms = _prepare_draft(spec, spec_path.parent, input_paths, target_lang, preview)
    elif preview:
        raise ValueError("--preview requires an edition initialized with inspect_pdf --draft")
    _assert_no_output_collision(out_html, review_path, input_paths)

    review_rows: list[dict] = []
    review_ids: set[str] = set()
    # Separate actual defined HTML IDs (`defined_ids`), TOC href references (`toc_ref_ids`),
    # and IDs reserved against auto-allocation (`reserved_for_auto`).
    # Topbar `toc-toggle` and `theme-toggle` are always rendered; `toggle-orig`, `sec-refs`,
    # `ref-N`, and `sec-prompts` are defined strictly when those elements are actually rendered.
    defined_ids: set[str] = {"toc-toggle", "theme-toggle"}
    reserved_for_auto: set[str] = {"toc-toggle", "theme-toggle", "toggle-orig", "sec-refs", "sec-prompts"}
    toc_ref_ids: set[str] = set()

    def define_id(identifier: str) -> str:
        if identifier in defined_ids:
            raise ValueError(f"Duplicate HTML id: {identifier!r}")
        defined_ids.add(identifier)
        reserved_for_auto.add(identifier)
        return identifier

    def reserve_ref_id(identifier: str) -> None:
        toc_ref_ids.add(identifier)
        reserved_for_auto.add(identifier)

    def allocate_unique_id(base: str) -> str:
        cand = base
        suffix = 2
        while cand in reserved_for_auto or cand in defined_ids:
            cand = f"{base}-{suffix}"
            suffix += 1
        defined_ids.add(cand)
        reserved_for_auto.add(cand)
        return cand

    def locate(item: dict, identifier: str, caption: str = "", context: str = "") -> dict | None:
        if "source" not in item:
            return None
        source = {**defaults, **item["source"]}
        if identifier in review_ids:
            raise ValueError(f"Duplicate source anchor: {identifier}")
        review_ids.add(identifier)
        review_rows.append(review_item(identifier, caption, source, reviewed, context))
        return source

    def section_content(section: dict) -> dict:
        if "file" not in section:
            return section
        path = spec_file(section["file"])
        if path.suffix.lower() == ".html":
            return {**section, "html": path.read_text(encoding="utf-8")}
        if path.suffix.lower() != ".json":
            raise ValueError(f"Section file must be .html or .json: {path}")
        fragment = _load_json_or_die(path)
        if not isinstance(fragment, dict) or ("id" in fragment and fragment["id"] != section["id"]):
            raise ValueError(f"Section file does not match {section['id']}: {path}")
        return {**fragment, **section}

    raw_labels = dict(spec.get("ui_labels") or {})
    if isinstance(args.get("ui_labels"), dict):
        raw_labels.update(args["ui_labels"])
    ui_labels = raw_labels or None
    ui = resolve_ui_strings(target_lang, ui_labels)

    figs_dir = spec_file(spec.get("figs_dir"))
    if figs_dir is not None and not figs_dir.is_dir():
        raise FileNotFoundError(f"Figure directory not found: {figs_dir}")
    optimize_images = args.get("optimize_images")
    if optimize_images is None:
        optimize_images = spec.get("optimize_images", False)
    b64, b64_paths = (
        load_b64_dir_with_paths(figs_dir, optimize=bool(optimize_images))
        if figs_dir
        else ({}, {})
    )
    if b64_paths:
        input_paths.update(b64_paths.values())
        _assert_no_output_collision(out_html, review_path, input_paths)
    figure_count = 0
    glossary_label = ui["glossary_label"]
    orig_caption_label = ui["orig_caption_label"]

    toc_items: list[str] = ['<ul class="toc-list">']
    section_blocks: list[str] = []

    refs_list = _load_json_or_die(refs_json) if refs_json else []
    if progress and (preview or progress["mode"] == "quick"):
        label = ui["draft_preview"] if preview else ui["quick"]
        accounted = progress["total"] - progress["pending"]
        section_blocks.append(f'<aside class="note">{html.escape(label)} · {accounted} / {progress["total"]}</aside>')

    hero = spec.get("hero", {})
    if hero:
        define_id("top")
        badges = "".join(f'<span class="badge">{b}</span>' for b in hero.get("badges", []))
        title_main = hero.get("title_target") or hero.get("title_zh") or spec.get("title", "")
        title_orig = hero.get("title_orig") or hero.get("title_en", "")
        section_blocks.append(
            f'<header class="paper-hero" id="top">\n'
            f'  <div class="badges">{badges}</div>\n'
            f'  <h1 class="paper-title-zh">{title_main}</h1>\n'
            f'  <div class="paper-title-en">{title_orig}</div>\n'
            f'  <div class="authors">{hero.get("authors_html", "")}</div>\n'
            f'</header>'
        )

    paragraph_count = 0
    for entry in sections:
        sec = section_content(entry)
        if "translations" in sec:
            raise ValueError("Translation fragments require a draft manifest")
        sid = define_id(anchor_id(sec["id"]))
        stitle = sec["title"]
        subs = sec.get("toc_subs", [])
        if subs:
            for s in subs:
                if isinstance(s, dict) and s.get("id"):
                    # toc_subs are href references (e.g. pointing to a table/figure/h3 id), not definitions.
                    reserve_ref_id(str(s["id"]))
            sub_lis = "".join(f'<li><a href="#{s["id"]}">{s["title"]}</a></li>' for s in subs)
            toc_items.append(f'  <li><a href="#{sid}">{stitle}</a><ul class="toc-list toc-sub">{sub_lis}</ul></li>')
        else:
            toc_items.append(f'  <li><a href="#{sid}">{stitle}</a></li>')

        body_parts = [f'<section class="sec" id="{sid}">\n  <h2 class="sec-h">{stitle}</h2>']
        body_parts.append(
            source_note(
                locate(sec, sid, context=json.dumps(sec, ensure_ascii=False, sort_keys=True)),
                original_caption_label=orig_caption_label,
            )
        )
        if sec.get("html"):
            body_parts.append(sec["html"])
        for blk in sec.get("blocks", []):
            btype = blk.get("type")
            if btype == "html":
                body_parts.append(blk["content"])
            elif btype == "paragraph":
                if not paragraph_count:
                    define_id("toggle-parallel")
                paragraph_count += 1
                pid = define_id(anchor_id(blk["id"]))
                original, target = blk["original"], blk["translation"]
                if not original.strip() or not target.strip():
                    raise ValueError(f"{pid}: expected both original and translation")
                flags = translation_flags(original, target, terms, target_lang)
                if flags:
                    hints[pid] = flags
                ctx = json.dumps([original, blk.get("note", ""), target_lang, terms], ensure_ascii=False, sort_keys=True)
                source = locate(blk, pid, html.escape(target), ctx)
                if source:
                    review_rows[-1].update(original=original, translation=target, flags=flags)
                body_parts.append(paragraph_html(blk, source, ui, len(refs_list)))
            elif btype == "figure":
                key = blk["key"]
                if key not in b64:
                    raise FileNotFoundError(f"Missing figure {key!r} (section {sid})")
                fid = define_id(anchor_id(blk["fid"]))
                cap_html = blk.get("caption") or blk.get("caption_zh", "")
                glo_html = blk.get("glossary") or blk.get("glossary_zh", "")
                alt_txt = blk.get("alt", "")
                max_w = blk.get("max_w", "100%")
                img_sha = hashlib.sha256(b64[key].encode("ascii")).hexdigest()
                fig_ctx = json.dumps(
                    {"key": key, "img_sha256": img_sha, "alt": alt_txt, "max_w": max_w, "glossary": glo_html},
                    ensure_ascii=False,
                    sort_keys=True,
                )
                body_parts.append(fig_html(
                    b64, key, fid, cap_html, glo_html, max_w,
                    source=locate(blk, fid, cap_html, fig_ctx), alt=alt_txt,
                    lazy=figure_count > 0, glossary_label=glossary_label,
                    collapsible_glossary=bool(blk.get("collapsible_glossary", False)),
                    original_caption_label=orig_caption_label,
                ))
                figure_count += 1
            elif btype == "table":
                tid = define_id(anchor_id(blk["id"]))
                define_id(f"{tid}-caption")
                caption = blk["caption"]
                notes_html = blk.get("notes_html", "")
                scroll = bool(blk.get("scroll", False))
                tbl_ctx = json.dumps(
                    {"table_inner_html": blk["table_inner_html"], "notes_html": notes_html, "scroll": scroll},
                    ensure_ascii=False,
                    sort_keys=True,
                )
                body_parts.append(wrap_tbl(
                    tid, caption, blk["table_inner_html"], notes_html,
                    source=locate(blk, tid, caption, tbl_ctx),
                    scroll=scroll,
                    original_caption_label=orig_caption_label,
                ))
            elif btype == "eq":
                num = str(blk["num"])
                identifier = blk.get("id") or (f"eq-{num}" if "source" in blk else "")
                if identifier:
                    define_id(anchor_id(identifier))
                eq_ctx = json.dumps(
                    {"num": num, "formula_html": blk["formula_html"]},
                    ensure_ascii=False,
                    sort_keys=True,
                )
                source = locate(blk, anchor_id(identifier), context=eq_ctx) if "source" in blk else None
                body_parts.append(eq_row(
                    blk["formula_html"], num,
                    anchor=anchor_id(identifier) if identifier else "", source=source,
                    original_caption_label=orig_caption_label,
                ))
            else:
                raise ValueError(f"Unknown block type {btype!r} (section {sid})")
        body_parts.append("</section>")
        section_blocks.append("\n".join(body_parts))

    refs_count = 0
    if refs_json:
        refs_count = len(refs_list)
        define_id("sec-refs")
        for idx in range(1, refs_count + 1):
            define_id(f"ref-{idx}")
        refs_toc = ui["refs_toc_label"].format(count=refs_count)
        refs_sec = ui["refs_sec_title"]
        toc_items.append(f'  <li><a href="#sec-refs">{refs_toc}</a></li>')
        section_blocks.append(
            f'<section class="sec" id="sec-refs"><h2 class="sec-h">{refs_sec}</h2>'
            f'{build_references_html(refs_list, target_lang=target_lang, ui_labels=ui_labels)}</section>'
        )

    prompt_count = 0
    skipped_prompts: list[dict[str, Any]] = []
    if prompts_json:
        prompts_dict = _load_json_or_die(prompts_json)
        summaries = spec.get("prompt_summaries", {})
        cards = []
        label_counts: dict[str, int] = {}
        for entry in prompts_dict.values():
            if isinstance(entry, dict) and entry.get("label"):
                lbl = str(entry["label"])
                label_counts[lbl] = label_counts.get(lbl, 0) + 1

        for k, entry in prompts_dict.items():
            if not isinstance(entry, dict):
                continue
            if "error" in entry:
                skipped_prompts.append({"key": k, "label": entry.get("label", k), "page": entry.get("page"), "error": entry["error"]})
                continue
            prompt_count += 1
            meta = summaries.get(k)
            if meta is None and entry.get("label") and label_counts.get(str(entry["label"]), 0) == 1:
                meta = summaries.get(str(entry["label"]), {})
            meta = meta or {}
            base_pid = re.sub(r"[^a-z0-9_-]+", "-", k.lower()).strip("-") or f"prompt-{prompt_count}"
            if not base_pid[0].isalpha():
                base_pid = f"prompt-{base_pid}"
            pid = allocate_unique_id(base_pid)
            cards.append(
                prompt_card_html(
                    pid=pid,
                    title_zh=meta.get("title") or meta.get("title_zh", entry.get("label", k)),
                    badge=meta.get("badge", f"p.{entry.get('page', '?')}"),
                    summary_zh=meta.get("summary") or meta.get("summary_zh", ""),
                    orig_text=entry.get("text", ""),
                    orig_cap=entry.get("caption", k),
                    target_lang=target_lang,
                    ui_labels=ui_labels,
                )
            )
        if skipped_prompts:
            sys.stderr.write(f"WARN: Skipped {len(skipped_prompts)} prompt entries with extraction errors: {[p['key'] for p in skipped_prompts]}\n")
        if cards:
            define_id("toggle-orig")
            define_id("sec-prompts")
            prompts_toc = ui["prompts_toc_label"].format(count=prompt_count)
            prompts_sec = ui["prompts_sec_title"]
            toc_items.append(f'  <li><a href="#sec-prompts">{prompts_toc}</a></li>')
            section_blocks.append(
                f'<section class="sec" id="sec-prompts"><h2 class="sec-h">{prompts_sec}</h2>{"".join(cards)}</section>'
            )

    extra = {}
    if progress:
        allowed = review_ids | ({"sec-refs"} if refs_count else set()) | ({"sec-prompts"} if prompt_count else set())
        dangling = set(progress["covered_by"].values()) - allowed
        if dangling:
            raise ValueError(f"Missing target for covered_by: {sorted(dangling)}")
        if not preview and not (paragraph_count or progress["structured"] or refs_count or prompt_count):
            raise ValueError("Draft contains no translated content")
        extra["translation"] = progress
    if paragraph_count or progress:
        extra["translation_flags"] = hints
    toc_items.append("</ul>")
    final_html = render_document(
        title=spec.get("title", ui["default_title"]),
        brand=spec.get("brand", ui["default_brand"]),
        subtitle=spec.get("subtitle", ui["default_subtitle"]),
        toc_html="\n".join(toc_items),
        sections_html="\n".join(section_blocks),
        storage_prefix=spec.get("storage_prefix", "paper"),
        orig_count=prompt_count,
        extra_css=spec.get("extra_css", ""),
        target_lang=target_lang,
        ui_labels=ui_labels,
    )
    if unbound := set(reviewed) - review_ids:
        raise ValueError(f"Review status contains unknown anchors: {sorted(unbound)}")
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(final_html, encoding="utf-8")
    _, report = audit_report(out_html, quiet=True)
    if review_path is not None:
        review_path.parent.mkdir(parents=True, exist_ok=True)
        review_path.write_text(
            json.dumps({"items": review_rows, **extra}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return {
        **extra,
        "out_html": str(out_html),
        "bytes": out_html.stat().st_size,
        "refs_count": refs_count,
        "prompt_cards": prompt_count,
        "skipped_prompts": skipped_prompts,
        "audit": report,
        "review_path": str(review_path) if review_path else None,
        "review_items": len(review_rows),
        "pending_or_revision": sum(item["status"] != "reviewed" for item in review_rows),
    }


def _write_json_stdout(obj: Any) -> None:
    payload = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.buffer.write(payload.encode("utf-8"))
        sys.stdout.buffer.flush()
    else:
        sys.stdout.write(json.dumps(obj, ensure_ascii=True, indent=2) + "\n")
        sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, dest="spec_path")
    parser.add_argument("--out", required=True, dest="out_html")
    parser.add_argument("--target-lang", help="Target BCP-47 language tag (e.g. zh-CN, en, ja, ko)")
    parser.add_argument("--review-out", help="Save a separate translation review checklist as JSON")
    parser.add_argument("--preview", action="store_true", help="Show translated portions and report pending IDs")
    parser.add_argument("--optimize-images", action="store_true", default=None)
    args = parser.parse_args()
    try:
        report = build_html_from_json(vars(args))
    except Exception as exc:
        sys.stderr.write(f"ERROR: {type(exc).__name__}: {exc}\n")
        raise SystemExit(1) from exc
    _write_json_stdout(report)
    raise SystemExit(0 if report["audit"]["result"] == "PASS" else 1)


if __name__ == "__main__":
    main()
