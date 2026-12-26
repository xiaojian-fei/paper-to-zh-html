#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 2: Extract styled tables (bold/underline/yellow-highlight/muted/triangles/badges), tcolorbox prompts, and linked references."""

from __future__ import annotations

import argparse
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


def parse_page_spec(spec: str, max_pages: int) -> list[int]:
    """Parse 1-indexed page ranges like '1,3,5-8,12' into sorted unique page numbers."""
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a_s, b_s = part.split("-", 1)
            a, b = int(a_s), int(b_s)
            for p in range(max(1, a), min(max_pages, b) + 1):
                pages.add(p)
        else:
            p = int(part)
            if 1 <= p <= max_pages:
                pages.add(p)
    return sorted(pages)


def rect_overlap_ratio(sr, fr) -> float:
    ix0, iy0 = max(sr[0], fr[0]), max(sr[1], fr[1])
    ix1, iy1 = min(sr[2], fr[2]), min(sr[3], fr[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area = max((sr[2] - sr[0]) * (sr[3] - sr[1]), 1e-6)
    return inter / area


def _unique_vertices(pts: list, tol: float = 0.6) -> list[tuple[float, float]]:
    """Deduplicate vector path vertices within tolerance so closed 3-edge triangles yield 3 unique points."""
    uniq: list[tuple[float, float]] = []
    for pt in pts:
        px, py = float(pt.x), float(pt.y)
        if not any(abs(px - ux) <= tol and abs(py - uy) <= tol for ux, uy in uniq):
            uniq.append((px, py))
    return uniq


def extract_tables(pdf_path: Path, pages_spec: str, out_path: Path) -> dict:
    """Dump exact row/column text together with PDF vector decorations (B, U, HL, muted grey, ▲/▼, outcome icons)."""
    pymupdf = require_pymupdf()
    lines_out: list[str] = []

    with pymupdf.open(pdf_path) as doc:
        pnos = parse_page_spec(pages_spec, len(doc))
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
                    line_pts = [pt for item in dr.get("items", []) if item[0] == "l" for pt in (item[1], item[2])]
                    uniq_pts = _unique_vertices(line_pts)
                    ym, xm = (r.y0 + r.y1) * 0.5, (r.x0 + r.x1) * 0.5
                    has_curves = any(item[0] in ("c", "qu") for item in dr.get("items", []))
                    if len(uniq_pts) == 3 and not has_curves and r.width < 10.0 and r.height < 10.0:
                        ys = [p[1] for p in uniq_pts]
                        mid_y = (min(ys) + max(ys)) * 0.5
                        above = sum(1 for y in ys if y < mid_y)
                        below = sum(1 for y in ys if y > mid_y)
                        if above != below:
                            tris.append((ym, xm, "▲" if above < below else "▼"))
                        else:
                            badges.append((ym, xm, "?"))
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


_PROMPT_ID_SUFFIX = (
    r"(?:(?:\d+(?:\.\d+)*(?:[A-Za-z]|\([A-Za-z0-9]+\))?"
    r"|[A-Za-z]\.?\d+(?:\.\d+)*(?:[A-Za-z]|\([A-Za-z0-9]+\))?"
    r"|(?:(?:X{1,3}|XL|L|LX{1,3})(?:I{1,3}|IV|V|VI{1,3}|IX)?|I{1,3}|IV|V|VI{1,3}|IX)(?:\([A-Za-z0-9]+\))?"
    r"|[A-Za-z](?:\([A-Za-z0-9]+\))?"
    r"|[一二三四五六七八九十百零〇]+))?"
)


def extract_prompt_boxes(pdf_path: Path, pages_spec: str, cap_prefix: str, out_path: Path) -> dict:
    """Extract enclosed prompt boxes (tcolorbox / rounded frames) immediately above matching captions."""
    pymupdf = require_pymupdf()
    # Allow optional whitespace after prefixes ending in space, `.`, or a CJK character (e.g. `Fig.`, `图`),
    # and match both English and CJK continuation markers `(continued)` / `（续）` / `(續)`.
    stripped_pref = cap_prefix.rstrip()
    escaped_pref = re.escape(stripped_pref)
    allow_opt_ws = cap_prefix.endswith((" ", ".")) or bool(re.search(r"[\u4e00-\u9fff]$", stripped_pref))
    pref_pat = rf"{escaped_pref}\s*" if allow_opt_ws else escaped_pref
    cap_re = re.compile(
        rf"^({pref_pat}{_PROMPT_ID_SUFFIX})(?:\s*[（(](?:续|續|cont\.?|continued)[）)])?\s*(?:[:：|｜]|\.(?:\s|$|(?=[\u4e00-\u9fff]))|\s+[—–-]\s+)",
        re.IGNORECASE,
    )
    boxes_out: dict[str, dict] = {}
    label_keys: dict[str, list[str]] = {}

    with pymupdf.open(pdf_path) as doc:
        pnos = parse_page_spec(pages_spec, len(doc))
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
            for seq, (cid, cbb, ctxt) in enumerate(caps, start=1):
                key = cid
                if key in boxes_out:
                    key = f"{cid}__p{pno}_{seq}"
                    suffix = 2
                    while key in boxes_out:
                        key = f"{cid}__p{pno}_{seq}_{suffix}"
                        suffix += 1
                label_keys.setdefault(cid, []).append(key)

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
                    boxes_out[key] = {"label": cid, "page": pno, "caption": ctxt, "error": "no enclosing drawing box"}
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
                boxes_out[key] = {
                    "label": cid,
                    "page": pno,
                    "box": [round(v, 1) for v in box],
                    "caption": ctxt,
                    "text": "\n".join(formatted),
                }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(boxes_out, indent=2, ensure_ascii=False), encoding="utf-8")
    errs = [k for k, v in boxes_out.items() if "error" in v]
    duplicates = {lbl: ks for lbl, ks in label_keys.items() if len(ks) > 1}
    print(f"Extracted {len(boxes_out)} prompt boxes -> {out_path} (errors={errs}, duplicates={duplicates})")
    return {"out_path": str(out_path), "count": len(boxes_out), "errors": errs, "duplicates": duplicates}


REF_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s*)?(?:References|Bibliography|参考文献|參考文獻|참고문헌|Références|Bibliographie|Literaturverzeichnis|Referencias|Referências|Список литературы|المراجع)$",
    re.IGNORECASE,
)
APPENDIX_HEADING_RE = re.compile(
    r"^(?:Appendix(?:\s+[A-Z0-9]\b.*)?|附录(?:\s*[A-Z0-9一二三四五六七八九十].*)?|附錄(?:\s*[A-Z0-9一二三四五六七八九十].*)?|付録(?:\s*[A-Z0-9].*)?|부록(?:\s*[A-Z0-9].*)?|Annexe(?:\s+[A-Z0-9]\b.*)?|Anhang(?:\s+[A-Z0-9]\b.*)?|Apéndice(?:\s+[A-Z0-9]\b.*)?|Apêndice(?:\s+[A-Z0-9]\b.*)?)$",
    re.IGNORECASE,
)


_REF_LINK_ONLY_RE = re.compile(
    r"^(?:https?://\S+|www\.\S+|doi:\s*\S+|10\.\d{4,9}/\S+|arXiv:\d{4}\.\d{4,5}(?:v\d+)?|\[(?:PDF|URL|Link|Code|DOI|arXiv)\])+$",
    re.IGNORECASE,
)


def _is_right_col_link_only(strict_left: list[tuple[object, str]], strict_right: list[tuple[object, str]]) -> bool:
    """Detect single-column references whose right-aligned URL/DOI spans sit on the same visual line."""
    if not strict_right:
        return False
    right_texts = [t.strip() for _, t in strict_right]
    # If every right-side line is purely a URL/DOI/link badge (and none start a numbered ref `[N]`),
    # treat them as same-line attachments to the left column rather than a separate second column.
    if all(_REF_LINK_ONLY_RE.fullmatch(t) for t in right_texts):
        return True
    left_numbered = any(re.match(r"^\[\d+\]\s", t) for _, t in strict_left)
    right_numbered = any(re.match(r"^\[\d+\]\s", t) for t in right_texts)
    if left_numbered and not right_numbered and all(
        re.match(r"^(?:https?://|www\.|doi:|10\.\d{4,9}/|arXiv:)", t, re.IGNORECASE) for t in right_texts
    ):
        return True
    return False


def extract_references(
    pdf_path: Path, start_page: int, end_page: int, out_path: Path, indent_threshold: float = 0.0
) -> dict:
    """Extract cleaned bibliography entries (1-col or 2-col) with hanging-indent grouping and PDF URI binding."""
    pymupdf = require_pymupdf()
    entries: list[dict] = []
    cur: dict | None = None
    started = False
    candidate_lines = 0

    with pymupdf.open(pdf_path) as doc:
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

            # Handle full-width / centered References or Appendix headings BEFORE column bucketing
            # so centered spanning headings are never dropped from two-column pages.
            # Also detect any in-column References heading on this page so a centered Appendix heading
            # lower on the same page is properly recognized as the page cutoff rather than discarded.
            sorted_raw = sorted(raw_lines, key=lambda z: (z[0].y0, z[0].x0))
            page_ref_y: float | None = None
            for r, t in sorted_raw:
                if REF_HEADING_RE.match(t):
                    page_ref_y = r.y0
                    break

            ref_start_y: float | None = None
            app_stop_y: float | None = None
            non_heading_lines: list[tuple[object, str]] = []
            for r, t in sorted_raw:
                spans_center = r.x0 < mid_x and r.x1 > mid_x
                if REF_HEADING_RE.match(t) and spans_center:
                    if ref_start_y is None:
                        ref_start_y = r.y1
                    started = True
                    continue
                if APPENDIX_HEADING_RE.match(t) and spans_center:
                    refs_active_on_page = started or (page_ref_y is not None and r.y0 >= page_ref_y)
                    if refs_active_on_page and (ref_start_y is None or r.y0 >= ref_start_y):
                        app_stop_y = r.y0
                        break
                    continue
                non_heading_lines.append((r, t))

            if ref_start_y is not None:
                non_heading_lines = [(r, t) for r, t in non_heading_lines if r.y0 >= ref_start_y - 2.0]
            if app_stop_y is not None:
                non_heading_lines = [(r, t) for r, t in non_heading_lines if r.y1 <= app_stop_y + 2.0]

            # Auto-detect 2-column layout:
            # (a) standard dense pages with >= 5 lines on each side of midpoint, OR
            # (b) shorter reference pages (e.g. 2-4 entries per column) where >= 2 lines sit strictly
            #     on each side, >= 80% of lines do not cross midpoint, and left/right lines share
            #     overlapping vertical bands side-by-side.
            strict_left = [(r, t) for r, t in non_heading_lines if r.x1 <= mid_x + 15]
            strict_right = [(r, t) for r, t in non_heading_lines if r.x0 >= mid_x - 15]
            non_spanning_ratio = (
                (len(strict_left) + len(strict_right)) / max(1, len(non_heading_lines))
            )
            side_by_side_pairs = sum(
                1
                for rl, _ in strict_left
                if any(rr.y0 <= rl.y1 + 4.0 and rr.y1 >= rl.y0 - 4.0 for rr, _ in strict_right)
            )
            two_col = (
                (len(strict_left) >= 5 and len(strict_right) >= 5)
                or (
                    len(strict_left) >= 2
                    and len(strict_right) >= 2
                    and non_spanning_ratio >= 0.8
                    and side_by_side_pairs >= 2
                    and not _is_right_col_link_only(strict_left, strict_right)
                )
            )
            if two_col:
                left_lines: list[tuple[object, str]] = []
                right_lines: list[tuple[object, str]] = []
                for r, t in non_heading_lines:
                    if r.x1 <= mid_x + 15:
                        left_lines.append((r, t))
                    elif r.x0 >= mid_x - 15:
                        right_lines.append((r, t))
                    elif (r.x0 + r.x1) * 0.5 < mid_x:
                        left_lines.append((r, t))
                    else:
                        right_lines.append((r, t))
                col_buckets = [
                    sorted(left_lines, key=lambda z: (z[0].y0, z[0].x0)),
                    sorted(right_lines, key=lambda z: (z[0].y0, z[0].x0)),
                ]
            else:
                col_buckets = [sorted(non_heading_lines, key=lambda z: (z[0].y0, z[0].x0))]

            # Keep page-wide cutoff (`app_stop_y`) separate from in-column stop (`stop_in_col`):
            # when `app_stop_y` clipped the page above a centered Appendix heading, BOTH columns above
            # `app_stop_y` must finish before stopping pagination.
            stop_in_col = False
            stop_after_page = app_stop_y is not None
            for bucket in col_buckets:
                if not bucket:
                    continue
                ref_xs = [r.x0 for r, t in bucket if not REF_HEADING_RE.match(t) and not APPENDIX_HEADING_RE.match(t)]
                thresh = indent_threshold if indent_threshold > 0 else ((min(ref_xs) if ref_xs else 70.0) + 4.5)

                for r, txt in bucket:
                    if REF_HEADING_RE.match(txt):
                        started = True
                        continue
                    if APPENDIX_HEADING_RE.match(txt):
                        if started:
                            stop_in_col = True
                            stop_after_page = True
                            break
                        continue
                    if not started:
                        if has_ref_heading:
                            continue
                        if pno == start_page and cur is None and r.x0 >= thresh:
                            continue
                        started = True
                    candidate_lines += 1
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
                if stop_in_col:
                    break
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
    warning = None
    if len(clean) == 0 and (has_ref_heading or candidate_lines > 0):
        warning = "References heading or candidate lines found, but 0 entries were extracted; inspect page range or pass --indent-x."
        sys.stderr.write(f"WARN: {warning}\n")
    order_warning = None
    numbered = [int(m.group(1)) for e in clean if (m := re.match(r"^\[(\d+)\]\s", e["text"]))]
    if len(numbered) >= 2 and any(numbered[i] >= numbered[i + 1] for i in range(len(numbered) - 1)):
        order_warning = f"Extracted numbered references are not strictly increasing ({numbered[:12]}); review column order."
        sys.stderr.write(f"WARN: {order_warning}\n")
    print(f"Extracted {len(clean)} clean reference entries -> {out_path}")
    res: dict = {"out_path": str(out_path), "count": len(clean)}
    if warning:
        res["warning"] = warning
    if order_warning:
        res["order_warning"] = order_warning
    return res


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
