#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 1: Inspect an academic PDF paper (text, outline ToC, links, captions, and optional page PNGs)."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from . import require_pymupdf
except ImportError:
    from pathlib import Path as _P
    import sys as _sys

    _sys.path.insert(0, str(_P(__file__).resolve().parent))
    from __init__ import require_pymupdf  # type: ignore


CAPTION_RE = re.compile(
    r"^((?:Figure|Fig\.?|Table|Algorithm|Box|Listing)\s+[A-Z0-9]+(?:\.[0-9]+)?)\s*:",
    re.IGNORECASE,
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


def inspect_pdf(pdf_path: Path, out_dir: Path, dpi: int = 180, skip_render: bool = False) -> None:
    pymupdf = require_pymupdf()
    out_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = out_dir / "pages"
    if not skip_render:
        pages_dir.mkdir(parents=True, exist_ok=True)

    doc = pymupdf.open(pdf_path)
    summary = {
        "file": str(pdf_path),
        "page_count": len(doc),
        "toc": doc.get_toc(),
        "pages": [],
    }
    text_chunks: list[str] = []
    figures: list[dict] = []
    tables: list[dict] = []
    others: list[dict] = []

    for idx, page in enumerate(doc):
        pno = idx + 1
        pw, ph = float(page.rect.width), float(page.rect.height)
        if not skip_render:
            pix_path = pages_dir / f"page_{pno:03d}.png"
            if not pix_path.exists():
                page.get_pixmap(dpi=dpi, alpha=False).save(pix_path)

        raw_text = page.get_text("text")
        text_chunks.append(f"=== PAGE {pno} ===\n{raw_text}")

        links = sorted({lk["uri"] for lk in page.get_links() if lk.get("uri")})
        imgs = page.get_images(full=True)
        drawings = page.get_drawings()

        # Scan line-level captions for accurate bbox & single/two-column classification
        page_caps: list[str] = []
        td = page.get_text("dict")
        for blk in td.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                txt = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
                if not txt:
                    continue
                m = CAPTION_RE.match(txt)
                if not m:
                    continue
                cap_id = m.group(1)
                bb = [round(v, 1) for v in ln["bbox"]]
                col = classify_column(bb, pw)
                sizes = [round(s.get("size", 0.0), 1) for s in ln.get("spans", [])]
                rec = {
                    "id": cap_id,
                    "page": pno,
                    "page_wh": [round(pw, 1), round(ph, 1)],
                    "col": col,
                    "bbox": bb,
                    "font_max": max(sizes) if sizes else 0.0,
                    "text": txt,
                }
                page_caps.append(f"{cap_id}: {txt[:90]}")
                low = cap_id.lower()
                if low.startswith("fig"):
                    figures.append(rec)
                elif low.startswith("table"):
                    tables.append(rec)
                else:
                    others.append(rec)

        summary["pages"].append(
            {
                "page": pno,
                "wh": [round(pw, 1), round(ph, 1)],
                "num_images": len(imgs),
                "num_drawings": len(drawings),
                "links": links,
                "captions": page_caps,
            }
        )

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    text_out = out_dir / "text.txt"
    text_out.write_text("\n".join(text_chunks), encoding="utf-8")
    assets_out = out_dir / "line_assets.json"
    assets_out.write_text(
        json.dumps({"figures": figures, "tables": tables, "others": others}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    line_count = len(text_out.read_text("utf-8").splitlines())
    print(f"PDF: {pdf_path.name} ({len(doc)} pages)")
    print(f"Written: {text_out} ({line_count} lines)")
    print(f"Captions detected: figures={len(figures)}, tables={len(tables)}, others={len(others)}")
    if not skip_render:
        print(f"Page PNGs rendered at {dpi} DPI -> {pages_dir}")
    return {
        "pdf": str(pdf_path),
        "page_count": len(doc),
        "text_path": str(text_out),
        "text_lines": line_count,
        "summary_path": str(out_dir / "summary.json"),
        "assets_path": str(assets_out),
        "pages_dir": None if skip_render else str(pages_dir),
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
    args = ap.parse_args()
    inspect_pdf(args.pdf.resolve(), args.out.resolve(), dpi=args.dpi, skip_render=args.skip_render)


if __name__ == "__main__":
    main()
