#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 1: Inspect an academic PDF paper (text, outline ToC, links, captions, and optional page PNGs)."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import sys
from pathlib import Path


def require_pymupdf():
    """Import and return pymupdf (fitz) with clear install guidance if absent."""
    try:
        return importlib.import_module("pymupdf")
    except ImportError:
        try:
            return importlib.import_module("fitz")
        except ImportError as exc:
            sys.stderr.write(
                "ERROR: PyMuPDF ('pymupdf') is required for PDF extraction/cropping.\n"
                "Install with:  pip install pymupdf pillow\n"
                "Or run via uv: uv run --with pymupdf --with pillow python3 <script.py> ...\n"
            )
            raise SystemExit(2) from exc


# Unified caption matcher: case-insensitive English keywords (including tight `Fig.1.` and `(continued)`),
# strict ID tokens (digits, appendix codes, single letters, Roman numerals 1-89, optional subfigure like 1(a)),
# plus CJK captions (e.g. 图三：, 图1.示例).
_ROMAN_ID = r"(?:(?:X{1,3}|XL|L|LX{1,3})(?:I{1,3}|IV|V|VI{1,3}|IX)?|I{1,3}|IV|V|VI{1,3}|IX)"
_EN_ID = (
    rf"(?:\d+(?:\.\d+)*(?:[A-Za-z]|\([A-Za-z0-9]+\))?"
    rf"|[A-Za-z]\.?\d+(?:\.\d+)*(?:[A-Za-z]|\([A-Za-z0-9]+\))?"
    rf"|(?i:{_ROMAN_ID})(?:\([A-Za-z0-9]+\))?"
    rf"|[A-Za-z](?:\([A-Za-z0-9]+\))?)"
)
_EN_CONT = r"(?:\s*\((?i:cont\.?|continued)\))?"
_CJK_ID = r"(?:[0-9一二三四五六七八九十百零〇]+(?:\.[0-9]+)*|[A-Za-z](?:\.?[0-9]+)*)(?:[A-Za-z]|\([A-Za-z0-9]+\))?"
_CJK_CONT = r"(?:\s*[（(](?:续|續|cont\.?|continued)[）)])?"

CAPTION_RE = re.compile(
    rf"^((?:(?i:Fig\.)\s*|(?i:Figure|Fig|Table|Algorithm|Box|Listing)\s+){_EN_ID}){_EN_CONT}\s*(?P<en_sep>[:：|｜]|\.(?:\s|$)|\s+[—–-]\s+)"
    rf"|^((?:图|圖|表|算法|框)\s*{_CJK_ID}){_CJK_CONT}\s*(?P<cjk_sep>[:：|｜]|\.(?:\s|$|(?=[\u4e00-\u9fff]))|\s+[—–-]\s+)"
)

_PROSE_LEAD_RE = re.compile(
    r"^(?:We|In|This|The|As|It|They|Our|Here|However|Moreover|Furthermore|Note|Notice|For|From|After|Before|When|While|Although|Because|Since)\b"
)


def classify_column(bbox: list[float] | tuple[float, ...], page_w: float) -> str:
    x0, _, x1, _ = bbox
    mid = page_w * 0.5
    if x0 < page_w * 0.35 and x1 > page_w * 0.62:
        return "FULL"
    if x1 <= mid + page_w * 0.04 and (x0 + x1) * 0.5 < mid:
        return "LEFT"
    if x0 >= mid - page_w * 0.04 and (x0 + x1) * 0.5 >= mid:
        return "RIGHT"
    return "FULL"


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


_PAGE_PNG_RE = re.compile(r"^page_(\d+)\.png$")


def _prepare_render_dir(pages_dir: Path, pdf_sha256: str, page_count: int, dpi: int) -> None:
    """Invalidate stale cached numeric page_NNN.png files whenever PDF, page count, or DPI changes."""
    pages_dir.mkdir(parents=True, exist_ok=True)
    meta_path = pages_dir / ".render_meta.json"
    expected = {"pdf_sha256": pdf_sha256, "page_count": page_count, "dpi": dpi}
    current = None
    if meta_path.exists():
        try:
            current = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            current = None
    if current != expected:
        for old_png in pages_dir.iterdir():
            if old_png.is_file() and _PAGE_PNG_RE.fullmatch(old_png.name):
                old_png.unlink(missing_ok=True)
        meta_path.write_text(json.dumps(expected, indent=2), encoding="utf-8")
    else:
        for old_png in pages_dir.iterdir():
            if not old_png.is_file():
                continue
            m = _PAGE_PNG_RE.fullmatch(old_png.name)
            if m and int(m.group(1)) > page_count:
                old_png.unlink(missing_ok=True)


DRAFT_MODES = ("full", "quick", "deep")


def _page_selection(value: str, count: int) -> set[int]:
    selected = set()
    for part in value.split(","):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part.strip())
        if not match:
            raise ValueError(f"Invalid page selection: {part!r}")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= count:
            raise ValueError(f"Page selection outside 1..{count}: {part}")
        selected.update(range(first, last + 1))
    return selected


def _draft_sections(blocks: list[tuple[int, str]], toc: list) -> list[dict]:
    """Prefer actual outline headings in extraction order. Never discard layout fragments."""
    headings = {(page, title.casefold().strip()) for level, title, page in toc if level == 1}
    unnumbered = {"abstract", "references", "bibliography", "acknowledgments", "acknowledgements",
                  "摘要", "参考文献", "致谢"}
    sections = []
    rows = []
    heading = ""
    size = 0

    def flush():
        if rows:
            sections.append({"heading": heading, "rows": list(rows)})
            rows.clear()

    for page, text in blocks:
        title = " ".join(text.split())
        bare = re.sub(r"^(?:\d+|[A-Z])[.:]?\s+", "", title)
        is_heading = len(title) <= 160 and (
            title.casefold() in unnumbered
            or (page, bare.casefold()) in headings
            or (page, title.casefold()) in headings
            or (not headings and re.fullmatch(r"\d{1,2}\.?\s+[A-Z][^.!?]{1,75}", title))
        )
        if is_heading or (rows and size + len(text) > 9000):
            flush()
            heading = title if is_heading else ""
            size = 0
        # Keep the heading in the source inventory. Its translation becomes the section title.
        kind = "heading" if is_heading else "caption" if CAPTION_RE.match(text) else "text"
        if kind == "text" and len(text) < 65:
            kind = "short"
        # One decision for a run of chart labels, while keeping the original lines visible.
        if (kind == "short" and rows and rows[-1]["kind"] == "short"
                and rows[-1]["page"] == page and len(rows[-1]["text"]) < 750):
            rows[-1]["text"] += "\n" + text
        else:
            rows.append({"page": page, "kind": kind, "text": text})
        size += len(text)
    flush()
    return sections


def _write_draft(out: Path, summary: dict, blocks: list, mode: str, lang: str) -> dict:
    sections = _draft_sections(blocks, summary["toc"])
    if not sections:
        return {"created": False, "reason": "No selectable text"}
    entries = []
    sources = {}
    number = 0

    def write_new(path: Path, data: dict) -> None:
        with path.open("x", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")

    for name in ("original", "sections"):
        (out / name).mkdir(exist_ok=True)
    write_new(out / "glossary.json", {"context": "", "terms": {}})
    for i, sec in enumerate(sections, start=1):
        sid = f"s{i:03d}"
        rows = sec["rows"]
        translations = {}
        for row in rows:
            number += 1
            row["id"] = f"p{number:04d}"
            translations[row["id"]] = ""
        original = out / "original" / f"{sid}.json"
        write_new(original, {"id": sid, **sec})
        sources[sid] = _file_sha256(original)
        fragment = f"sections/{sid}.json"
        write_new(out / fragment, {"id": sid, "translations": translations})
        entries.append({"id": sid, "file": fragment, "heading": sec["heading"],
                        "pages": [rows[0]["page"], rows[-1]["page"]]})
    spec = {
        "target_lang": lang,
        "draft": {"pdf_sha256": summary["pdf_sha256"], "mode": mode, "target_lang": lang,
                  "sources": sources},
        "sections": entries,
    }
    write_new(out / "edition.json", spec)
    return {"created": True, "spec_path": str(out / "edition.json"), "mode": mode,
            "sections": len(entries), "units": number}


def _existing_draft(out: Path, digest: str, mode: str | None, lang: str) -> dict | None:
    path = out / "edition.json"
    if not path.exists():
        if mode and any((out / p).exists() for p in ("original", "sections", "glossary.json")):
            raise ValueError("Work files already exist without edition.json. Use a fresh directory.")
        return None
    if not mode and not (out / "original").exists():
        return None
    info = json.loads(path.read_text(encoding="utf-8")).get("draft", {})
    if info.get("pdf_sha256") != digest:
        raise ValueError("This directory contains a different edition. Use a fresh directory.")
    if mode and (info.get("mode"), info.get("target_lang")) != (mode, lang):
        raise ValueError("Different draft mode or target language. Use a fresh directory.")
    return {"created": False, "spec_path": str(path), "mode": info["mode"], "sections": len(info["sources"])}


def inspect_pdf(pdf_path: Path, out_dir: Path, dpi: int = 180, skip_render: bool = False,
                *, draft: str | None = None, target_lang: str = "zh-CN",
                render_pages: str | None = None) -> dict:
    if draft is not None and draft not in DRAFT_MODES:
        raise ValueError(f"Invalid draft mode: {draft}")
    if skip_render and render_pages is not None:
        raise ValueError("Choose either skip_render or render_pages")
    pymupdf = require_pymupdf()
    out_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = out_dir / "pages"
    pdf_sha256 = _file_sha256(pdf_path)

    existing = _existing_draft(out_dir, pdf_sha256, draft, target_lang)
    draft_blocks = []
    with pymupdf.open(pdf_path) as doc:
        page_count = len(doc)
        selected = _page_selection(render_pages, page_count) if render_pages is not None else None
        if not skip_render:
            _prepare_render_dir(pages_dir, pdf_sha256, page_count, dpi)

        summary = {
            "file": str(pdf_path),
            "pdf_sha256": pdf_sha256,
            "page_count": page_count,
            "toc": doc.get_toc(),
            "pages": [],
        }
        text_chunks: list[str] = []
        figures: list[dict] = []
        tables: list[dict] = []
        others: list[dict] = []
        rendered_pages: list[str] = []
        low_text_pages: list[int] = []
        image_only_pages: list[int] = []
        total_chars = 0

        for idx, page in enumerate(doc):
            pno = idx + 1
            pw, ph = float(page.rect.width), float(page.rect.height)
            page_area = max(pw * ph, 1.0)
            if not skip_render and (selected is None or pno in selected):
                pix_path = pages_dir / f"page_{pno:03d}.png"
                if not pix_path.exists():
                    page.get_pixmap(dpi=dpi, alpha=False).save(pix_path)
                rendered_pages.append(str(pix_path))

            raw_text = page.get_text("text")
            char_count = len(raw_text.strip())
            total_chars += char_count
            text_chunks.append(f"=== PAGE {pno} ===\n{raw_text}")

            links = sorted({lk["uri"] for lk in page.get_links() if lk.get("uri")})
            imgs = page.get_images(full=True)
            img_infos = page.get_image_info(xrefs=True)
            drawings = page.get_drawings()

            img_area = 0.0
            for im in img_infos:
                bb = im["bbox"]
                w = max(0.0, min(pw, bb[2]) - max(0.0, bb[0]))
                h = max(0.0, min(ph, bb[3]) - max(0.0, bb[1]))
                img_area += w * h
            image_area_ratio = round(min(1.0, img_area / page_area), 3)

            is_low_text = char_count < 20
            is_image_only = (char_count == 0 and (len(imgs) > 0 or len(drawings) > 0)) or (
                is_low_text and image_area_ratio >= 0.35
            )
            if is_low_text:
                low_text_pages.append(pno)
            if is_image_only:
                image_only_pages.append(pno)

            graphic_rects = [tuple(im["bbox"]) for im in img_infos] + [
                tuple(dr["rect"])
                for dr in drawings
                if (dr["rect"].width > 8.0 and dr["rect"].height > 8.0)
            ]

            # Scan line-level captions for accurate bbox & single/two-column classification
            page_caps: list[str] = []
            td = page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)
            for blk in td.get("blocks", []):
                if blk.get("type") != 0:
                    continue
                lines = []
                for ln in blk.get("lines", []):
                    txt = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
                    if not txt:
                        continue
                    if draft and not existing:
                        lines.append(txt)
                    m = CAPTION_RE.match(txt)
                    if not m:
                        continue
                    cap_id = m.group(1) or m.group(3)
                    sep = (m.group("en_sep") or m.group("cjk_sep") or "").strip()
                    rest = txt[m.end():].strip()
                    bb = [round(v, 1) for v in ln["bbox"]]
                    col = classify_column(bb, pw)
                    sizes = [round(s.get("size", 0.0), 1) for s in ln.get("spans", [])]
                    low = cap_id.lower()
                    is_fig = low.startswith("fig") or cap_id.startswith(("图", "圖"))
                    is_tbl = low.startswith("table") or cap_id.startswith("表")

                    mid_x = pw * 0.5
                    def _horiz_related(gr: tuple[float, ...]) -> bool:
                        # Either overlaps caption horizontally, spans across page center (wide figure),
                        # or lies in the same half-column for FULL captions.
                        if col == "FULL":
                            return True
                        spans_mid = gr[0] < mid_x - 10.0 and gr[2] > mid_x + 10.0
                        if spans_mid:
                            return True
                        return min(gr[2], bb[2] + 25.0) > max(gr[0], bb[0] - 25.0)

                    has_nearby_graphic = any(
                        _horiz_related(gr)
                        and (
                            (gr[3] <= bb[1] + 6.0 and bb[1] - gr[3] < 220.0)
                            or (gr[1] >= bb[3] - 6.0 and gr[1] - bb[3] < 160.0)
                        )
                        for gr in graphic_rects
                    )
                    needs_review = False
                    review_reason = ""
                    if sep == "." and _PROSE_LEAD_RE.match(rest) and (not is_fig or not has_nearby_graphic):
                        needs_review = True
                        review_reason = "period delimiter followed by prose-like sentence start"

                    rec = {
                        "id": cap_id,
                        "page": pno,
                        "page_wh": [round(pw, 1), round(ph, 1)],
                        "col": col,
                        "bbox": bb,
                        "font_max": max(sizes) if sizes else 0.0,
                        "text": txt,
                        "needs_review": needs_review,
                    }
                    if review_reason:
                        rec["review_reason"] = review_reason
                    page_caps.append(f"{cap_id}: {txt[:90]}")
                    if is_fig:
                        figures.append(rec)
                    elif is_tbl:
                        tables.append(rec)
                    else:
                        others.append(rec)
                if lines:
                    draft_blocks.append((pno, "\n".join(lines)))

            summary["pages"].append(
                {
                    "page": pno,
                    "wh": [round(pw, 1), round(ph, 1)],
                    "char_count": char_count,
                    "image_area_ratio": image_area_ratio,
                    "low_text": is_low_text,
                    "num_images": len(imgs),
                    "num_drawings": len(drawings),
                    "links": links,
                    "captions": page_caps,
                }
            )

    likely_scanned = page_count > 0 and (
        total_chars == 0 or (len(image_only_pages) == page_count)
    )
    ocr_check_recommended = page_count > 0 and (
        likely_scanned
        or len(image_only_pages) > 0
        or (len(low_text_pages) / page_count >= 0.5 and total_chars < page_count * 40)
    )
    summary["total_chars"] = total_chars
    summary["low_text_pages"] = low_text_pages
    summary["image_only_pages"] = image_only_pages
    summary["likely_scanned"] = likely_scanned
    summary["ocr_check_recommended"] = ocr_check_recommended
    summary["rendered_pages"] = rendered_pages

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    text_out = out_dir / "text.txt"
    text_out.write_text("\n".join(text_chunks), encoding="utf-8")
    assets_out = out_dir / "line_assets.json"
    assets_out.write_text(
        json.dumps({"figures": figures, "tables": tables, "others": others}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    draft_info = {}
    if draft:
        draft_info = existing or _write_draft(out_dir, summary, draft_blocks, draft, target_lang)
        print(f"Draft: {json.dumps(draft_info, ensure_ascii=False)}")
    line_count = len(text_out.read_text("utf-8").splitlines())
    print(f"PDF: {pdf_path.name} ({page_count} pages)")
    print(f"Written: {text_out} ({line_count} lines, {total_chars} chars)")
    if likely_scanned:
        print("WARN: No selectable body text detected; PDF appears image-only (OCR likely required).")
    elif ocr_check_recommended:
        print(
            f"WARN: Spot-check recommended for possible scanned pages: "
            f"image_only_pages={image_only_pages}, low_text_pages={low_text_pages}"
        )
    print(f"Captions detected: figures={len(figures)}, tables={len(tables)}, others={len(others)}")
    if not skip_render:
        print(f"Page PNGs rendered at {dpi} DPI -> {pages_dir} ({len(rendered_pages)} files)")
    return {
        **({"draft": draft_info} if draft else {}),
        "pdf": str(pdf_path),
        "pdf_sha256": pdf_sha256,
        "page_count": page_count,
        "total_chars": total_chars,
        "low_text_pages": low_text_pages,
        "image_only_pages": image_only_pages,
        "likely_scanned": likely_scanned,
        "ocr_check_recommended": ocr_check_recommended,
        "text_path": str(text_out),
        "text_lines": line_count,
        "summary_path": str(out_dir / "summary.json"),
        "assets_path": str(assets_out),
        "pages_dir": None if skip_render else str(pages_dir),
        "rendered_pages": rendered_pages,
        "figures_count": len(figures),
        "tables_count": len(tables),
        "others_count": len(others),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract paged text, outline, links, and caption bboxes from a PDF.")
    ap.add_argument("--pdf", required=True, type=Path, help="Input academic PDF path")
    ap.add_argument("--out", required=True, type=Path, help="Output inspection workspace directory")
    ap.add_argument("--dpi", type=int, default=180, help="DPI for page PNG previews (default: 180)")
    ap.add_argument("--skip-render", action="store_true", help="Only extract text & JSON without rendering page PNGs")
    ap.add_argument("--render-pages", help="Only render these 1-based pages, e.g. 1,4-6")
    ap.add_argument("--draft", choices=DRAFT_MODES, help="Initialize or resume a translation workspace")
    ap.add_argument("--target-lang", default="zh-CN", help="Draft target language (default zh-CN)")
    args = ap.parse_args()
    try:
        inspect_pdf(args.pdf.resolve(), args.out.resolve(), dpi=args.dpi, skip_render=args.skip_render,
                    draft=args.draft, target_lang=args.target_lang, render_pages=args.render_pages)
    except ValueError as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
