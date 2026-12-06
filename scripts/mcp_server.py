#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Harness-agnostic MCP (Model Context Protocol) stdio JSON-RPC 2.0 server for paper-to-zh-html.

Requires only Python >=3.10 standard library for MCP transport (pymupdf + pillow needed only when
invoking PDF extraction/cropping/image-audit tools). Works across Antigravity, Claude Code,
OpenAI Codex CLI, Cursor, Gemini CLI, OpenCode, VS Code, and any standard MCP stdio host.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import sys
import traceback
from pathlib import Path
from typing import Any, Callable

SKILL_ROOT = Path(__file__).resolve().parent.parent
if __package__:
    from . import load_json_or_die, require_pymupdf
    from .audit_html import audit_report
    from .crop_and_verify_assets import run_auto_crop, run_manifest_crop
    from .extract_tables_and_boxes import extract_prompt_boxes, extract_references, extract_tables
    from .html_theme import (
        build_references_html,
        eq_row,
        fig_html,
        load_b64_dir,
        prompt_card_html,
        render_document,
        resolve_ui_strings,
        wrap_tbl,
    )
    from .inspect_pdf import inspect_pdf
    from .source_notes import anchor_id, review_item, source_note
else:
    if str(SKILL_ROOT) not in sys.path:
        sys.path.insert(0, str(SKILL_ROOT))
    from scripts import load_json_or_die, require_pymupdf
    from scripts.audit_html import audit_report
    from scripts.crop_and_verify_assets import run_auto_crop, run_manifest_crop
    from scripts.extract_tables_and_boxes import extract_prompt_boxes, extract_references, extract_tables
    from scripts.html_theme import (
        build_references_html,
        eq_row,
        fig_html,
        load_b64_dir,
        prompt_card_html,
        render_document,
        resolve_ui_strings,
        wrap_tbl,
    )
    from scripts.inspect_pdf import inspect_pdf
    from scripts.source_notes import anchor_id, review_item, source_note

SERVER_NAME = "paper-to-zh-html"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


def _tool_inspect_pdf(args: dict[str, Any]) -> dict[str, Any]:
    return inspect_pdf(
        pdf_path=Path(args["pdf_path"]).expanduser().resolve(),
        out_dir=Path(args["out_dir"]).expanduser().resolve(),
        dpi=int(args.get("dpi", 180)),
        skip_render=bool(args.get("skip_render", False)),
    )


def _tool_read_pdf_text_slice(args: dict[str, Any]) -> dict[str, Any]:
    target = Path(args["path"]).expanduser().resolve()
    page = int(args.get("page", 0))
    if target.suffix.lower() == ".pdf" and page > 0:
        pymupdf = require_pymupdf()
        doc = pymupdf.open(target)
        if not (1 <= page <= len(doc)):
            raise ValueError(f"Page {page} out of range (1..{len(doc)})")
        txt = doc[page - 1].get_text("text")
        return {"path": str(target), "page": page, "page_count": len(doc), "text": txt}

    if not target.exists():
        raise FileNotFoundError(f"File not found: {target}")
    all_lines = target.read_text(encoding="utf-8").splitlines()
    start = max(1, int(args.get("start_line", 1)))
    end = min(len(all_lines), int(args.get("end_line", start + 199)))
    if end - start + 1 > 400:
        end = start + 399
    sliced = [f"{i}: {all_lines[i - 1]}" for i in range(start, end + 1)]
    return {
        "path": str(target),
        "total_lines": len(all_lines),
        "start_line": start,
        "end_line": end,
        "text": "\n".join(sliced),
    }


def _tool_extract_styled_tables(args: dict[str, Any]) -> dict[str, Any]:
    return extract_tables(
        pdf_path=Path(args["pdf_path"]).expanduser().resolve(),
        pages_spec=str(args["pages"]),
        out_path=Path(args["out_path"]).expanduser().resolve(),
    )


def _tool_extract_prompt_boxes(args: dict[str, Any]) -> dict[str, Any]:
    return extract_prompt_boxes(
        pdf_path=Path(args["pdf_path"]).expanduser().resolve(),
        pages_spec=str(args["pages"]),
        cap_prefix=str(args.get("prefix", "Figure ")),
        out_path=Path(args["out_path"]).expanduser().resolve(),
    )


def _tool_extract_references(args: dict[str, Any]) -> dict[str, Any]:
    return extract_references(
        pdf_path=Path(args["pdf_path"]).expanduser().resolve(),
        start_page=int(args["start_page"]),
        end_page=int(args["end_page"]),
        out_path=Path(args["out_path"]).expanduser().resolve(),
        indent_threshold=float(args.get("indent_x", 0.0)),
    )


def _attach_contact_sheets_content(summary: dict[str, Any], include_images: bool) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = [{"type": "text", "text": json.dumps(summary, ensure_ascii=False, indent=2)}]
    if include_images:
        for sp_str in summary.get("contact_sheets", []):
            sp = Path(sp_str)
            if sp.exists():
                b64 = base64.b64encode(sp.read_bytes()).decode("ascii")
                content.append({"type": "image", "data": b64, "mimeType": "image/png"})
    return content


def _tool_crop_figures_auto(args: dict[str, Any]) -> dict[str, Any]:
    res = run_auto_crop(
        pdf_path=Path(args["pdf_path"]).expanduser().resolve(),
        line_assets_path=Path(args["assets_json_path"]).expanduser().resolve(),
        out_dir=Path(args["out_dir"]).expanduser().resolve(),
        dpi=int(args.get("dpi", 220)),
        body_min_pt=float(args.get("body_min_pt", 9.4)),
        skip_prefix=str(args.get("skip_prefix", "")),
    )
    res["_attach_images"] = bool(args.get("include_contact_sheet_images", False))
    return res


def _tool_crop_from_manifest(args: dict[str, Any]) -> dict[str, Any]:
    res = run_manifest_crop(
        pdf_path=Path(args["pdf_path"]).expanduser().resolve(),
        manifest_path=Path(args["manifest_path"]).expanduser().resolve(),
        out_dir=Path(args["out_dir"]).expanduser().resolve(),
    )
    res["_attach_images"] = bool(args.get("include_contact_sheet_images", False))
    return res


def _tool_build_html_from_json(args: dict[str, Any]) -> dict[str, Any]:
    """Assemble a standalone CSP-safe offline reading edition HTML from a structured JSON spec in any target language."""
    spec_path = Path(args["spec_path"]).expanduser().resolve()
    out_html = Path(args["out_html"]).expanduser().resolve()
    spec = load_json_or_die(spec_path)

    def spec_file(value: str | None) -> Path | None:
        return (spec_path.parent / Path(value).expanduser()).resolve() if value else None

    review_path = spec_file(args.get("review_out")) if args.get("review_out") else None
    if out_html == spec_path or review_path in (spec_path, out_html):
        raise ValueError("Spec, HTML and review paths must be distinct")

    defaults = spec.get("source") or {}
    review_status_path = spec_file(spec.get("review_status_file"))
    reviewed = load_json_or_die(review_status_path) if review_status_path else {}
    review_rows: list[dict] = []
    review_ids: set[str] = set()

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
        fragment = load_json_or_die(path)
        if not isinstance(fragment, dict) or ("id" in fragment and fragment["id"] != section["id"]):
            raise ValueError(f"Section file does not match {section['id']}: {path}")
        return {**fragment, **section}

    target_lang = str(args.get("target_lang") or spec.get("target_lang") or "zh-CN")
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
    b64 = load_b64_dir(figs_dir, optimize=bool(optimize_images)) if figs_dir else {}
    figure_count = 0
    glossary_label = (
        "读图提示" if target_lang.lower() == "zh-cn"
        else "讀圖提示" if target_lang.lower() == "zh-tw" else "Reading notes"
    )

    toc_items: list[str] = ['<ul class="toc-list">']
    section_blocks: list[str] = []

    hero = spec.get("hero", {})
    if hero:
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

    for entry in spec.get("sections", []):
        sec = section_content(entry)
        sid = anchor_id(sec["id"])
        stitle = sec["title"]
        subs = sec.get("toc_subs", [])
        if subs:
            sub_lis = "".join(f'<li><a href="#{s["id"]}">{s["title"]}</a></li>' for s in subs)
            toc_items.append(f'  <li><a href="#{sid}">{stitle}</a><ul class="toc-list toc-sub">{sub_lis}</ul></li>')
        else:
            toc_items.append(f'  <li><a href="#{sid}">{stitle}</a></li>')

        body_parts = [f'<section class="sec" id="{sid}">\n  <h2 class="sec-h">{stitle}</h2>']
        body_parts.append(source_note(locate(sec, sid, context=json.dumps(sec, ensure_ascii=False, sort_keys=True))))
        if sec.get("html"):
            body_parts.append(sec["html"])
        for blk in sec.get("blocks", []):
            btype = blk.get("type")
            if btype == "html":
                body_parts.append(blk["content"])
            elif btype == "figure":
                key = blk["key"]
                if key not in b64:
                    raise FileNotFoundError(f"Missing figure {key!r} (section {sid})")
                fid = anchor_id(blk["fid"])
                cap_html = blk.get("caption") or blk.get("caption_zh", "")
                glo_html = blk.get("glossary") or blk.get("glossary_zh", "")
                body_parts.append(fig_html(
                    b64, key, fid, cap_html, glo_html, blk.get("max_w", "100%"),
                    source=locate(blk, fid, cap_html, glo_html), alt=blk.get("alt", ""),
                    lazy=figure_count > 0, glossary_label=glossary_label,
                ))
                figure_count += 1
            elif btype == "table":
                tid = anchor_id(blk["id"])
                caption = blk["caption"]
                body_parts.append(wrap_tbl(
                    tid, caption, blk["table_inner_html"], blk.get("notes_html", ""),
                    source=locate(blk, tid, caption, blk["table_inner_html"] + blk.get("notes_html", "")), scroll=blk.get("scroll", False),
                ))
            elif btype == "eq":
                num = str(blk["num"])
                identifier = blk.get("id") or (f"eq-{num}" if "source" in blk else "")
                source = locate(blk, anchor_id(identifier), context=blk["formula_html"]) if "source" in blk else None
                body_parts.append(eq_row(
                    blk["formula_html"], num,
                    anchor=anchor_id(identifier) if identifier else "", source=source,
                ))
            else:
                raise ValueError(f"Unknown block type {btype!r} (section {sid})")
        body_parts.append("</section>")
        section_blocks.append("\n".join(body_parts))

    refs_json = spec_file(spec.get("refs_json"))
    refs_count = 0
    if refs_json:
        refs_list = load_json_or_die(refs_json)
        refs_count = len(refs_list)
        refs_toc = ui["refs_toc_label"].format(count=refs_count)
        refs_sec = ui["refs_sec_title"]
        toc_items.append(f'  <li><a href="#sec-refs">{refs_toc}</a></li>')
        section_blocks.append(
            f'<section class="sec" id="sec-refs"><h2 class="sec-h">{refs_sec}</h2>'
            f'{build_references_html(refs_list, target_lang=target_lang, ui_labels=ui_labels)}</section>'
        )

    prompts_json = spec_file(spec.get("prompts_json"))
    prompt_count = 0
    if prompts_json:
        prompts_dict = load_json_or_die(prompts_json)
        summaries = spec.get("prompt_summaries", {})
        cards = []
        for k, entry in prompts_dict.items():
            if "error" in entry:
                continue
            prompt_count += 1
            meta = summaries.get(k, {})
            pid = k.lower().replace(" ", "-").replace(".", "-")
            cards.append(
                prompt_card_html(
                    pid=pid,
                    title_zh=meta.get("title") or meta.get("title_zh", k),
                    badge=meta.get("badge", f"p.{entry.get('page', '?')}"),
                    summary_zh=meta.get("summary") or meta.get("summary_zh", ""),
                    orig_text=entry.get("text", ""),
                    orig_cap=entry.get("caption", k),
                    target_lang=target_lang,
                    ui_labels=ui_labels,
                )
            )
        if cards:
            prompts_toc = ui["prompts_toc_label"].format(count=prompt_count)
            prompts_sec = ui["prompts_sec_title"]
            toc_items.append(f'  <li><a href="#sec-prompts">{prompts_toc}</a></li>')
            section_blocks.append(
                f'<section class="sec" id="sec-prompts"><h2 class="sec-h">{prompts_sec}</h2>{"".join(cards)}</section>'
            )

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
    _, report = audit_report(out_html)
    if review_path is not None:
        review_path.parent.mkdir(parents=True, exist_ok=True)
        review_path.write_text(
            json.dumps({"items": review_rows}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return {
        "out_html": str(out_html),
        "bytes": out_html.stat().st_size,
        "refs_count": refs_count,
        "prompt_cards": prompt_count,
        "audit": report,
        "review_path": str(review_path) if review_path else None,
        "review_items": len(review_rows),
        "pending_or_revision": sum(item["status"] != "reviewed" for item in review_rows),
    }


def _tool_audit_html(args: dict[str, Any]) -> dict[str, Any]:
    _, report = audit_report(
        html_path=Path(args["html_path"]).expanduser().resolve(),
        expect_tables=int(args.get("expect_tables", -1)),
        expect_toggles=int(args.get("expect_toggles", -1)),
        expect_refs=int(args.get("expect_refs", -1)),
        expect_unique_imgs=int(args.get("expect_unique_imgs", -1)),
    )
    return report


TOOLS: list[dict[str, Any]] = [
    {
        "name": "inspect_pdf",
        "description": "Extract full paged text (text.txt), outline ToC, URLs, column-classified Figure/Table/Box caption bboxes (line_assets.json), and optional preview PNGs from a PDF.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string", "description": "Absolute path to the academic PDF file"},
                "out_dir": {"type": "string", "description": "Working directory for text/summary/assets/pages outputs"},
                "dpi": {"type": "integer", "default": 180, "description": "Preview PNG DPI (default 180)"},
                "skip_render": {"type": "boolean", "default": False, "description": "Skip rendering page PNG previews"},
            },
            "required": ["pdf_path", "out_dir"],
        },
        "_fn": _tool_inspect_pdf,
    },
    {
        "name": "read_pdf_text_slice",
        "description": "Read a line slice from extracted text.txt (up to 400 lines) or extract raw text of a specific 1-indexed PDF page directly.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to extracted text.txt OR input .pdf file"},
                "start_line": {"type": "integer", "default": 1, "description": "1-indexed start line when reading text.txt"},
                "end_line": {"type": "integer", "default": 200, "description": "1-indexed inclusive end line (capped to +400 lines)"},
                "page": {"type": "integer", "default": 0, "description": "1-indexed PDF page number when reading a .pdf directly"},
            },
            "required": ["path"],
        },
        "_fn": _tool_read_pdf_text_slice,
    },
    {
        "name": "extract_styled_tables",
        "description": "Extract styled tables from PDF pages preserving vector bold, underlines (U), highlight boxes (HL), muted zeros (~), ▲/▼ arrows, and outcome badges.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "pages": {"type": "string", "description": "1-indexed page ranges like '9-13,15,62-69'"},
                "out_path": {"type": "string", "description": "Output .txt path"},
            },
            "required": ["pdf_path", "pages", "out_path"],
        },
        "_fn": _tool_extract_styled_tables,
    },
    {
        "name": "extract_prompt_boxes",
        "description": "Extract enclosed prompt/case boxes above matching captions while preserving indentation into JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "pages": {"type": "string", "description": "1-indexed page range like '84-95'"},
                "prefix": {"type": "string", "default": "Figure ", "description": "Caption prefix such as 'Figure H.' or 'Box '"},
                "out_path": {"type": "string", "description": "Output .json path"},
            },
            "required": ["pdf_path", "pages", "out_path"],
        },
        "_fn": _tool_extract_prompt_boxes,
    },
    {
        "name": "extract_references",
        "description": "Extract single- or two-column hanging-indented Bibliography entries with PDF URI binding into clean JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "start_page": {"type": "integer"},
                "end_page": {"type": "integer"},
                "out_path": {"type": "string"},
                "indent_x": {"type": "number", "default": 0.0, "description": "Optional hanging-indent x threshold (auto-detected if 0)"},
            },
            "required": ["pdf_path", "start_page", "end_page", "out_path"],
        },
        "_fn": _tool_extract_references,
    },
    {
        "name": "crop_figures_auto",
        "description": "Automatically crop figures above captions using per-column prose ceiling detection and generate tiled _verify_sheet_*.png contact sheets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "assets_json_path": {"type": "string", "description": "Path to line_assets.json from inspect_pdf"},
                "out_dir": {"type": "string", "description": "Directory for cropped PNGs, crop_manifest.json, and contact sheets"},
                "dpi": {"type": "integer", "default": 220},
                "body_min_pt": {"type": "number", "default": 9.4},
                "skip_prefix": {"type": "string", "default": ""},
                "include_contact_sheet_images": {"type": "boolean", "default": False, "description": "Return _verify_sheet PNGs inline as base64 image blocks"},
            },
            "required": ["pdf_path", "assets_json_path", "out_dir"],
        },
        "_fn": _tool_crop_figures_auto,
    },
    {
        "name": "crop_from_manifest",
        "description": "Crop exact figure/icon PNGs from a tuned crop_manifest.json list and regenerate contact sheets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdf_path": {"type": "string"},
                "manifest_path": {"type": "string"},
                "out_dir": {"type": "string"},
                "include_contact_sheet_images": {"type": "boolean", "default": False},
            },
            "required": ["pdf_path", "manifest_path", "out_dir"],
        },
        "_fn": _tool_crop_from_manifest,
    },
    {
        "name": "build_html_from_json",
        "description": "Assemble a self-contained, CSP-protected offline interactive HTML reading edition (in Chinese or any target_lang) from a structured JSON spec reusing html_theme.py.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec_path": {"type": "string", "description": "JSON build spec with hero, toc, sections, figs_dir, refs_json, prompts_json, optional target_lang & ui_labels"},
                "out_html": {"type": "string", "description": "Destination .html file path"},
                "review_out": {"type": "string", "description": "Optional translation review checklist JSON path (relative paths are resolved beside the spec)"},
                "optimize_images": {"type": "boolean", "description": "Try pixel-identical lossless WebP when smaller than PNG"},
                "target_lang": {"type": "string", "default": "zh-CN", "description": "Target BCP-47 language tag (e.g. zh-CN, en, ja, ko, fr, de, es, pt, ru, ar)"},
                "ui_labels": {"type": "object", "description": "Optional custom overrides for UI button/section labels"},
            },
            "required": ["spec_path", "out_html"],
        },
        "_fn": _tool_build_html_from_json,
    },
    {
        "name": "audit_html",
        "description": "Validate offline HTML CSP, unique IDs, internal anchors, base64-only images (PIL verify), rectangular tables, escaped XML tags, braces, dollars, and JS syntax.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html_path": {"type": "string"},
                "expect_tables": {"type": "integer", "default": -1},
                "expect_toggles": {"type": "integer", "default": -1},
                "expect_refs": {"type": "integer", "default": -1},
                "expect_unique_imgs": {"type": "integer", "default": -1},
            },
            "required": ["html_path"],
        },
        "_fn": _tool_audit_html,
    },
]

TOOL_MAP: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {t["name"]: t["_fn"] for t in TOOLS}

def _resolve_resource_path(rel_path: str) -> Path:
    candidates = [
        SKILL_ROOT / rel_path,
        Path(sys.prefix) / "share" / "paper-to-zh-html" / rel_path,
        SKILL_ROOT / "share" / "paper-to-zh-html" / rel_path,
    ]
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError(f"Resource file not found for {rel_path}: checked {[str(c) for c in candidates]}")


RESOURCES: list[dict[str, Any]] = [
    {"uri": "paper-to-zh-html://skill", "name": "SKILL.md", "mimeType": "text/markdown", "rel_path": "SKILL.md", "description": "Main workflow instructions"},
    {"uri": "paper-to-zh-html://references/layout-and-cropping", "name": "layout-and-cropping.md", "mimeType": "text/markdown", "rel_path": "references/layout-and-cropping.md", "description": "Multi-column cropping and PDF style recovery guide"},
    {"uri": "paper-to-zh-html://references/pedagogy-and-translation", "name": "pedagogy-and-translation.md", "mimeType": "text/markdown", "rel_path": "references/pedagogy-and-translation.md", "description": "Translation fidelity and undergraduate teaching notes guide"},
    {"uri": "paper-to-zh-html://references/prompt-cards-and-refs", "name": "prompt-cards-and-refs.md", "mimeType": "text/markdown", "rel_path": "references/prompt-cards-and-refs.md", "description": "Collapsible prompt cards and reference extraction guide"},
]

RESOURCE_MAP = {r["uri"]: r for r in RESOURCES}


def _handle_request(req: dict[str, Any]) -> dict[str, Any] | None:
    method = req.get("method", "")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "notifications/initialized" or req_id is None:
        return None

    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion", "2024-11-05")
            proto = client_proto if client_proto in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[-1]
            result = {
                "protocolVersion": proto,
                "capabilities": {"tools": {}, "prompts": {}, "resources": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {
                "tools": [
                    {"name": t["name"], "description": t["description"], "inputSchema": t["inputSchema"]}
                    for t in TOOLS
                ]
            }
        elif method == "tools/call":
            tname = params.get("name", "")
            targs = params.get("arguments") or {}
            if tname not in TOOL_MAP:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {tname}"}}
            buf = io.StringIO()
            err_buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err_buf):
                    res_obj = TOOL_MAP[tname](targs)
                attach_imgs = bool(res_obj.pop("_attach_images", False))
                content = _attach_contact_sheets_content(res_obj, attach_imgs)
                is_err = (tname == "audit_html" and res_obj.get("result") != "PASS")
                result = {"content": content, "isError": is_err}
            except SystemExit as exc:
                err_txt = err_buf.getvalue().strip() or buf.getvalue().strip() or f"SystemExit({exc.code})"
                result = {"content": [{"type": "text", "text": err_txt}], "isError": True}
            except Exception as exc:
                extra_err = err_buf.getvalue().strip()
                err_txt = f"{type(exc).__name__}: {exc}\n" + (f"{extra_err}\n" if extra_err else "") + traceback.format_exc()
                result = {"content": [{"type": "text", "text": err_txt}], "isError": True}
        elif method == "prompts/list":
            result = {
                "prompts": [
                    {
                        "name": "paper_to_zh_html_workflow",
                        "description": "Guided 5-stage workflow to turn a PDF paper into an offline interactive HTML reading edition in any target language (default zh-CN).",
                        "arguments": [
                            {"name": "pdf_path", "description": "Path to input PDF paper", "required": True},
                            {"name": "out_html", "description": "Output .html file path", "required": True},
                            {"name": "target_lang", "description": "Target BCP-47 language tag (default zh-CN; e.g. en, ja, ko, fr, de, es)", "required": False},
                        ],
                    }
                ]
            }
        elif method == "prompts/get":
            pname = params.get("name")
            if pname != "paper_to_zh_html_workflow":
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown prompt: {pname}"}}
            pargs = params.get("arguments") or {}
            pdf_p = pargs.get("pdf_path", "/path/to/paper.pdf")
            out_h = pargs.get("out_html", "/path/to/PAPER_OUT.html")
            tlang = pargs.get("target_lang", "zh-CN")
            msg = (
                f"Follow paper-to-zh-html 5-stage workflow for `{pdf_p}` -> `{out_h}` (target_lang={tlang}):\n"
                f"1. Call inspect_pdf(pdf_path='{pdf_p}', out_dir='/tmp/paper_work')\n"
                f"2. Read slices via read_pdf_text_slice, and call extract_styled_tables / extract_prompt_boxes / extract_references\n"
                f"3. Call crop_figures_auto, visually inspect all _verify_sheet_*.png images, refine crop_manifest.json via crop_from_manifest if needed\n"
                f"4. Build faithful HTML + learner-friendly teaching notes in '{tlang}' via build_html_from_json(target_lang='{tlang}') or scripts/html_theme.py\n"
                f"5. Run audit_html(html_path='{out_h}') and ensure RESULT=PASS."
            )
            result = {"description": "5-stage PDF -> Interactive HTML workflow", "messages": [{"role": "user", "content": {"type": "text", "text": msg}}]}
        elif method == "resources/list":
            result = {
                "resources": [
                    {"uri": r["uri"], "name": r["name"], "mimeType": r["mimeType"], "description": r["description"]}
                    for r in RESOURCES
                ]
            }
        elif method == "resources/read":
            uri = params.get("uri", "")
            if uri not in RESOURCE_MAP:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": f"Resource not found: {uri}"}}
            res_entry = RESOURCE_MAP[uri]
            text = _resolve_resource_path(res_entry["rel_path"]).read_text(encoding="utf-8")
            result = {"contents": [{"uri": uri, "mimeType": res_entry["mimeType"], "text": text}]}
        else:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": f"{type(exc).__name__}: {exc}"}}


def _read_message(stream: io.BufferedReader) -> tuple[dict[str, Any] | None, str]:
    """Read one JSON-RPC message, supporting both newline-delimited MCP stdio and Content-Length framing."""
    while True:
        line_bytes = stream.readline()
        if not line_bytes:
            return None, "ndjson"
        line_str = line_bytes.decode("utf-8", errors="replace").strip()
        if not line_str:
            continue
        if line_str.lower().startswith("content-length:"):
            length = int(line_str.split(":", 1)[1].strip())
            while True:
                hdr = stream.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stream.read(length)
            return json.loads(body.decode("utf-8")), "lsp"
        return json.loads(line_str), "ndjson"


def _write_message(stream: io.BufferedWriter, msg: dict[str, Any], framing: str) -> None:
    payload = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    if framing == "lsp":
        header = f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
        stream.write(header + payload)
    else:
        stream.write(payload + b"\n")
    stream.flush()


def main() -> None:
    in_buf = sys.stdin.buffer
    out_buf = sys.stdout.buffer
    while True:
        try:
            req, framing = _read_message(in_buf)
        except Exception as exc:
            sys.stderr.write(f"[mcp_server] Parse error: {exc}\n")
            continue
        if req is None:
            break
        resp = _handle_request(req)
        if resp is not None:
            _write_message(out_buf, resp, framing)


if __name__ == "__main__":
    main()
