#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 2: Extract styled tables (bold/underline/yellow-highlight/muted/triangles/badges), tcolorbox prompts, and linked references."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from . import require_pymupdf, parse_page_spec
except ImportError:
    from pathlib import Path as _P
    import sys as _sys

    _sys.path.insert(0, str(_P(__file__).resolve().parent))
    from __init__ import require_pymupdf, parse_page_spec  # type: ignore


def rect_overlap_ratio(sr, fr) -> float:
    ix0, iy0 = max(sr[0], fr[0]), max(sr[1], fr[1])
    ix1, iy1 = min(sr[2], fr[2]), min(sr[3], fr[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area = max((sr[2] - sr[0]) * (sr[3] - sr[1]), 1e-6)
    return inter / area


def extract_tables(pdf_path: Path, pages_spec: str, out_path: Path) -> None:
    """Dump exact row/column text together with PDF vector decorations (B, U, HL, muted grey, ▲/▼, outcome icons)."""
    pymupdf = require_pymupdf()
    doc = pymupdf.open(pdf_path)
    pnos = parse_page_spec(pages_spec, len(doc))
    lines_out: list[str] = []

    for pno in pnos:
        page = doc[pno - 1]
        fills: list[tuple[tuple[float, ...], tuple[int, int, int]]] = []
        ulines: list[tuple[float, float, float, float]] = []
        badges: list[tuple[float, float, str]] = []
        tris: list[tuple[float, float, str]] = []

        for dr in page.get_drawings():
            r = dr["rect"]
            fill = dr.get("fill")
            rgb = tuple(round(v * 255) for v in fill) if fill else None
            # Thin horizontal rules directly beneath spans act as table best-result underlines
            if r.height <= 1.8 and 4.0 < r.width < 55.0 and dr.get("color"):
                ulines.append((r.x0, r.y0, r.x1, r.y1))
            # Pastel cell highlights (yellow, blue, tint)
            if rgb and rgb != (255, 255, 255) and r.width > 8.0 and 5.0 < r.height < 36.0:
                fills.append((tuple(r), rgb))
            # Tiny outcome icons & vector delta triangles
            if rgb and 1.5 < r.width < 12.0 and 1.5 < r.height < 12.0:
                pts = [pt for item in dr.get("items", []) if item[0] == "l" for pt in (item[1], item[2])]
                ym, xm = (r.y0 + r.y1) * 0.5, (r.x0 + r.x1) * 0.5
                if len(pts) in (3, 4) and r.width < 8.0 and r.height < 8.0:
                    mid_y = (min(pt.y for pt in pts) + max(pt.y for pt in pts)) * 0.5
                    up = sum(1 for pt in pts if pt.y < mid_y) < sum(1 for pt in pts if pt.y > mid_y)
                    tris.append((ym, xm, "▲" if up else "▼"))
                elif rgb[1] > 140 and rgb[0] < 80:
                    badges.append((ym, xm, "✓"))
                elif rgb[0] > 180 and rgb[1] < 100:
                    badges.append((ym, xm, "✗"))
                elif rgb[0] > 200 and rgb[1] > 100 and rgb[2] < 100:
                    badges.append((ym, xm, "⏱"))

        spans: list[dict] = []
        for blk in page.get_text("dict").get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                for sp in ln.get("spans", []):
                    txt = sp.get("text", "").strip()
                    if not txt:
                        continue
                    sb = sp["bbox"]
                    font = sp.get("font", "")
                    col_int = sp.get("color", 0)
                    rgb_txt = ((col_int >> 16) & 255, (col_int >> 8) & 255, col_int & 255)
                    is_bold = ("Bold" in font) or ("Medi" in font) or ("CMBX" in font) or bool(sp.get("flags", 0) & 16)
                    is_ul = any(
                        abs(ul[1] - sb[3]) < 3.5 and (min(ul[2], sb[2]) - max(ul[0], sb[0])) > 0.4 * max(1.0, sb[2] - sb[0])
                        for ul in ulines
                    )
                    hl_rgb = next((fc for fr, fc in fills if rect_overlap_ratio(sb, fr) > 0.3), None)
                    is_muted = all(115 <= c <= 195 for c in rgb_txt) and max(rgb_txt) - min(rgb_txt) < 12
                    spans.append(
                        {
                            "x": round(sb[0], 1),
                            "x1": round(sb[2], 1),
                            "y": round((sb[1] + sb[3]) * 0.5, 1),
                            "t": txt,
                            "b": is_bold,
                            "u": is_ul,
                            "hl": hl_rgb,
                            "m": is_muted,
                        }
                    )

        spans.sort(key=lambda s: (s["y"], s["x"]))
        rows: list[list[dict]] = []
        for sp in spans:
            if not rows or abs(sp["y"] - rows[-1][0]["y"]) > 3.5:
                rows.append([sp])
            else:
                rows[-1].append(sp)

        lines_out.append(f"=== PAGE {pno} ===")
        for row in rows:
            row.sort(key=lambda c: c["x"])
            ry = row[0]["y"]
            parts: list[str] = []
            for c in row:
                tags: list[str] = []
                if c["b"]:
                    tags.append("B")
                if c["u"]:
                    tags.append("U")
                if c["hl"]:
                    tags.append(f"HL{c['hl']}")
                if c["m"]:
                    tags.append("~")
                for ty, tx, dc in tris:
                    if abs(ty - ry) < 4.5 and 0 <= (tx - c["x1"]) < 14:
                        tags.append(dc)
                parts.append(f"[{''.join(tags)}:{c['t']}]@{c['x']}" if tags else f"{c['t']}@{c['x']}")
            row_badges = [f"{k}@{round(bx,1)}" for by, bx, k in sorted(badges) if abs(by - ry) < 4.8]
            bsuf = f"  || BADGES={row_badges}" if row_badges else ""
            lines_out.append(f"y={ry:5.1f} | " + "  ".join(parts) + bsuf)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines_out), encoding="utf-8")
    print(f"Wrote {out_path} ({len(lines_out)} lines across {len(pnos)} pages)")
    return {"out_path": str(out_path), "lines": len(lines_out), "pages": pnos}


def extract_prompt_boxes(pdf_path: Path, pages_spec: str, cap_prefix: str, out_path: Path) -> None:
    """Extract enclosed prompt boxes (tcolorbox / rounded frames) immediately above matching captions."""
    pymupdf = require_pymupdf()
    doc = pymupdf.open(pdf_path)
    pnos = parse_page_spec(pages_spec, len(doc))
    cap_re = re.compile(rf"^({re.escape(cap_prefix)}[A-Za-z0-9.]*)\s*:")
    boxes_out: dict[str, dict] = {}

    for pno in pnos:
        page = doc[pno - 1]
        td = page.get_text("dict")
        caps: list[tuple[str, tuple[float, ...], str]] = []
        for blk in td.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                txt = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
                m = cap_re.match(txt)
                if m:
                    caps.append((m.group(1), tuple(ln["bbox"]), txt))

        drawings = page.get_drawings()
        for cid, cbb, ctxt in caps:
            cx0, cy0, cx1, _ = cbb
            cands = [
                d["rect"]
                for d in drawings
                if d["rect"].width > 140
                and d["rect"].height > 18
                and d["rect"].y1 <= cy0 + 4
                and (cy0 - d["rect"].y1) < 48
                and (min(d["rect"].x1, cx1 + 60) - max(d["rect"].x0, cx0 - 60)) > 40
            ]
            cands.sort(key=lambda r: (cy0 - r.y1, -r.height))
            if not cands:
                boxes_out[cid] = {"page": pno, "caption": ctxt, "error": "no enclosing drawing box"}
                continue
            box = cands[0]
            inner = page.get_text("dict", clip=pymupdf.Rect(box.x0 + 2, box.y0 + 2, box.x1 - 2, box.y1 - 2))
            raw_lines: list[tuple[float, float, str]] = []
            for blk in inner.get("blocks", []):
                if blk.get("type") != 0:
                    continue
                for ln in blk.get("lines", []):
                    t = "".join(s.get("text", "") for s in ln.get("spans", []))
                    raw_lines.append((ln["bbox"][1], ln["bbox"][0] - box.x0, t))
            raw_lines.sort(key=lambda z: (round(z[0], 1), z[1]))
            min_x = min((x for _, x, t in raw_lines if t.strip()), default=6.0)
            formatted = [(" " * max(0, int(round((x - min_x) / 4.2)))) + t.rstrip() for _, x, t in raw_lines]
            boxes_out[cid] = {
                "page": pno,
                "box": [round(v, 1) for v in box],
                "caption": ctxt,
                "text": "\n".join(formatted),
            }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(boxes_out, indent=2, ensure_ascii=False), encoding="utf-8")
    errs = [k for k, v in boxes_out.items() if "error" in v]
    print(f"Extracted {len(boxes_out)} prompt boxes -> {out_path} (errors={errs})")
    return {"out_path": str(out_path), "count": len(boxes_out), "errors": errs}


REF_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s*)?(?:References|Bibliography|参考文献|參考文獻|참고문헌|Références|Bibliographie|Literaturverzeichnis|Referencias|Referências|Список литературы|المراجع)$"
)
APPENDIX_HEADING_RE = re.compile(
    r"^(?:Appendix(?:\s+[A-Z]\b.*)?|附录(?:\s*[A-Z0-9].*)?|附錄(?:\s*[A-Z0-9].*)?|付録(?:\s*[A-Z0-9].*)?|부록(?:\s*[A-Z0-9].*)?|Annexe(?:\s+[A-Z]\b.*)?|Anhang(?:\s+[A-Z]\b.*)?|Apéndice(?:\s+[A-Z]\b.*)?|Apêndice(?:\s+[A-Z]\b.*)?)$"
)


def extract_references(
    pdf_path: Path, start_page: int, end_page: int, out_path: Path, indent_threshold: float = 0.0
) -> None:
    """Extract cleaned bibliography entries (1-col or 2-col) with hanging-indent grouping and PDF URI binding."""
    pymupdf = require_pymupdf()
    doc = pymupdf.open(pdf_path)
    entries: list[dict] = []
    cur: dict | None = None
    started = False

    # Pre-check whether an explicit "References"/"Bibliography" header appears in the range
    has_ref_heading = False
    for pno in range(max(1, start_page), min(len(doc), end_page) + 1):
        for b in doc[pno - 1].get_text("dict").get("blocks", []):
            if b.get("type") == 0:
                for ln in b.get("lines", []):
                    t = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
                    if REF_HEADING_RE.match(t):
                        has_ref_heading = True
                        break

    for pno in range(max(1, start_page), min(len(doc), end_page) + 1):
        page = doc[pno - 1]
        pw, ph = float(page.rect.width), float(page.rect.height)
        mid_x = pw * 0.5
        page_links = [(lk["from"], lk["uri"]) for lk in page.get_links() if lk.get("uri")]
        td = page.get_text("dict")

        raw_lines: list[tuple[object, str]] = []
        for blk in td.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                r = pymupdf.Rect(ln["bbox"])
                if r.y0 < 48 or r.y1 > ph - 45:
                    continue
                t = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
                if t:
                    raw_lines.append((r, t))

        # Auto-detect 2-column layout if substantial lines exist strictly on left and right of page midpoint
        left_lines = [(r, t) for r, t in raw_lines if r.x1 <= mid_x + 15]
        right_lines = [(r, t) for r, t in raw_lines if r.x0 >= mid_x - 15]
        two_col = len(left_lines) >= 5 and len(right_lines) >= 5
        col_buckets = (
            [sorted(left_lines, key=lambda z: (z[0].y0, z[0].x0)), sorted(right_lines, key=lambda z: (z[0].y0, z[0].x0))]
            if two_col
            else [[z for z in sorted(raw_lines, key=lambda z: (z[0].y0, z[0].x0))]]
        )

        stop_after_page = False
        for bucket in col_buckets:
            if not bucket or stop_after_page:
                continue
            ref_xs = [r.x0 for r, t in bucket if not REF_HEADING_RE.match(t) and not APPENDIX_HEADING_RE.match(t)]
            thresh = indent_threshold if indent_threshold > 0 else ((min(ref_xs) if ref_xs else 70.0) + 4.5)

            for r, txt in bucket:
                if REF_HEADING_RE.match(txt):
                    started = True
                    continue
                if APPENDIX_HEADING_RE.match(txt):
                    if started:
                        stop_after_page = True
                        break
                    continue
                if not started:
                    if has_ref_heading:
                        continue
                    if pno == start_page and cur is None and r.x0 >= thresh:
                        continue
                    started = True
                line_uris = [u for lrect, u in page_links if lrect.intersects(r + (-2, -2, 2, 2))]
                is_new = r.x0 <= thresh or bool(re.match(r"^\[\d+\]\s", txt))
                if is_new:
                    if cur:
                        entries.append(cur)
                    cur = {"parts": [txt], "uris": list(dict.fromkeys(line_uris))}
                elif cur:
                    cur["parts"].append(txt)
                    for u in line_uris:
                        if u not in cur["uris"]:
                            cur["uris"].append(u)
        if stop_after_page:
            break

    if cur:
        entries.append(cur)

    clean: list[dict] = []
    for e in entries:
        joined = ""
        for part in e["parts"]:
            if not joined:
                joined = part
            elif joined.endswith("-"):
                joined = joined[:-1] + part
            else:
                joined = joined + " " + part
        joined = re.sub(r"\s+", " ", joined).strip()
        clean.append({"text": joined, "uris": e["uris"]})

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Extracted {len(clean)} clean reference entries -> {out_path}")
    return {"out_path": str(out_path), "count": len(clean)}


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract PDF tables, prompt boxes, and references cleanly.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ap_t = sub.add_parser("tables", help="Extract styled table rows (bold/underline/highlight/badges/arrows)")
    ap_t.add_argument("--pdf", required=True, type=Path)
    ap_t.add_argument("--pages", required=True, help="1-indexed pages, e.g. '9-13,15,62-69'")
    ap_t.add_argument("--out", required=True, type=Path)

    ap_p = sub.add_parser("prompts", help="Extract bordered prompt boxes matching caption prefix")
    ap_p.add_argument("--pdf", required=True, type=Path)
    ap_p.add_argument("--pages", required=True, help="1-indexed page range, e.g. '84-95'")
    ap_p.add_argument("--prefix", default="Figure ", help="Caption prefix (e.g. 'Figure H.' or 'Figure ')")
    ap_p.add_argument("--out", required=True, type=Path)

    ap_r = sub.add_parser("refs", help="Extract hyperlinked bibliography entries")
    ap_r.add_argument("--pdf", required=True, type=Path)
    ap_r.add_argument("--start-page", required=True, type=int)
    ap_r.add_argument("--end-page", required=True, type=int)
    ap_r.add_argument("--indent-x", type=float, default=0.0, help="Optional fixed x0 split (auto-detected if 0)")
    ap_r.add_argument("--out", required=True, type=Path)

    args = ap.parse_args()
    if args.cmd == "tables":
        extract_tables(args.pdf.resolve(), args.pages, args.out.resolve())
    elif args.cmd == "prompts":
        extract_prompt_boxes(args.pdf.resolve(), args.pages, args.prefix, args.out.resolve())
    elif args.cmd == "refs":
        extract_references(args.pdf.resolve(), args.start_page, args.end_page, args.out.resolve(), args.indent_x)


if __name__ == "__main__":
    main()
