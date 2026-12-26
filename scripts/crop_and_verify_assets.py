#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 3: Heuristic or manifest-driven figure/icon cropping + automatic visual contact sheet generator."""

from __future__ import annotations

import argparse
import importlib
import json
import math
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


def require_pillow(with_draw: bool = False):
    """Import and return PIL.Image (and optionally ImageDraw) with clear install guidance if absent."""
    try:
        Image = importlib.import_module("PIL.Image")
        if with_draw:
            ImageDraw = importlib.import_module("PIL.ImageDraw")
            return Image, ImageDraw
        return Image
    except ImportError as exc:
        sys.stderr.write(
            "ERROR: Pillow ('pillow') is required for image verification and contact sheets.\n"
            "Install with:  pip install pymupdf pillow\n"
            "Or run via uv: uv run --with pymupdf --with pillow python3 <script.py> ...\n"
        )
        raise SystemExit(2) from exc


def load_json_or_die(path: Path):
    if not path.exists():
        sys.stderr.write(f"ERROR: File not found: {path}\n")
        raise SystemExit(2)
    return json.loads(path.read_text(encoding="utf-8"))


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

CAPTION_LINE_RE = re.compile(
    rf"^(?:(?:(?i:Fig\.)\s*|(?i:Figure|Fig|Table|Algorithm|Box|Listing)\s+){_EN_ID}{_EN_CONT}\s*(?:[:：|｜]|\.(?:\s|$)|\s+[—–-]\s+)"
    rf"|(?:图|圖|表|算法|框)\s*{_CJK_ID}{_CJK_CONT}\s*(?:[:：|｜]|\.(?:\s|$|(?=[\u4e00-\u9fff]))|\s+[—–-]\s+))"
)

_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def build_contact_sheets(items: list[tuple[str, Path]], out_dir: Path, per_sheet: int = 10, cols: int = 2) -> list[Path]:
    """Tile cropped images with resolution/size labels onto verification sheets for rapid visual QA."""
    Image, ImageDraw = require_pillow(with_draw=True)
    cell_w, cell_h = 900, 560
    sheets: list[Path] = []
    for si in range(0, len(items), per_sheet):
        chunk = items[si : si + per_sheet]
        rows = (len(chunk) + cols - 1) // cols
        canvas = Image.new("RGB", (cols * cell_w, rows * cell_h), (242, 245, 250))
        draw = ImageDraw.Draw(canvas)
        for idx, (label, fp) in enumerate(chunk):
            r, c = divmod(idx, cols)
            x0, y0 = c * cell_w, r * cell_h
            with Image.open(fp) as raw_im:
                im = raw_im.convert("RGB")
            aw, ah = cell_w - 30, cell_h - 48
            scale = min(aw / im.width, ah / im.height, 1.0)
            nw, nh = max(1, int(im.width * scale)), max(1, int(im.height * scale))
            im_r = im.resize((nw, nh), Image.Resampling.LANCZOS)
            draw.rectangle([x0 + 8, y0 + 32, x0 + cell_w - 8, y0 + cell_h - 8], fill=(255, 255, 255), outline=(190, 200, 215))
            canvas.paste(im_r, (x0 + 15 + (aw - nw) // 2, y0 + 36 + (ah - nh) // 2))
            draw.text((x0 + 12, y0 + 10), f"{label} ({im.width}x{im.height}, {fp.stat().st_size // 1024}KB)", fill=(20, 40, 80))
        sp = out_dir / f"_verify_sheet_{len(sheets) + 1}.png"
        canvas.save(sp, format="PNG", optimize=True)
        sheets.append(sp)
    return sheets


def col_filter(bb: tuple[float, ...], col: str, mid_x: float) -> bool:
    x0, _, x1, _ = bb
    cx = (x0 + x1) * 0.5
    if col == "LEFT":
        return cx < mid_x and x1 < mid_x + 15.0
    if col == "RIGHT":
        return cx > mid_x and x0 > mid_x - 15.0
    return True


def is_prose_or_caption(txt: str, font0: str, size: float, body_min_pt: float) -> bool:
    if CAPTION_LINE_RE.match(txt):
        return True
    # Body prose usually uses regular/bold serif or sans at standard body font size; chart labels are smaller or short
    if size >= body_min_pt and len(txt.split()) >= 5 and ("Bold" in font0 or "Regu" in font0 or "CMR" in font0 or "Nimbus" in font0 or "Times" in font0):
        return True
    return False


def _collect_bounds(
    page, td: dict, col: str, cap_y0: float, pw: float, mid_x: float, body_min_pt: float
) -> tuple[list[tuple[float, float, float, float]], list[tuple[float, float, float, float]], float]:
    """Collect graphical bboxes and chart-text bboxes strictly within [ceiling_y, cap_y0) for column `col`."""
    ceiling_y = 48.0
    col_lines: list[dict] = []
    for blk in td.get("blocks", []):
        if blk.get("type") != 0:
            continue
        for ln in blk.get("lines", []):
            txt = "".join(s.get("text", "") for s in ln.get("spans", [])).strip()
            if not txt:
                continue
            lbb = tuple(ln["bbox"])
            if col_filter(lbb, col, mid_x):
                fonts = [s.get("font", "") for s in ln.get("spans", [])]
                sizes = [s.get("size", 0.0) for s in ln.get("spans", [])]
                col_lines.append({"bbox": lbb, "text": txt, "font": fonts[0] if fonts else "", "size": max(sizes or [0.0])})
            if lbb[3] >= cap_y0 - 2.0:
                continue
            if col == "LEFT" and lbb[0] > mid_x:
                continue
            if col == "RIGHT" and lbb[2] < mid_x:
                continue
            f0 = ln["spans"][0].get("font", "") if ln.get("spans") else ""
            sz = max((s.get("size", 0.0) for s in ln.get("spans", [])), default=0.0)
            if is_prose_or_caption(txt, f0, sz, body_min_pt):
                ceiling_y = max(ceiling_y, lbb[3] + 2.0)

    graphic_bbs: list[tuple[float, float, float, float]] = []
    for im in page.get_image_info(xrefs=True):
        bb = tuple(im["bbox"])
        if bb[1] >= ceiling_y - 3.0 and bb[3] <= cap_y0 + 2.0 and col_filter(bb, col, mid_x):
            graphic_bbs.append(bb)
    for dr in page.get_drawings():
        bb = tuple(dr["rect"])
        if bb[3] - bb[1] < 0.3 and bb[2] - bb[0] > pw * 0.65 and bb[1] < 65.0:
            continue
        if bb[1] >= ceiling_y - 3.0 and bb[3] <= cap_y0 + 2.0 and col_filter(bb, col, mid_x):
            graphic_bbs.append(bb)

    text_bbs: list[tuple[float, float, float, float]] = []
    for ln in col_lines:
        bb = ln["bbox"]
        if bb[1] >= ceiling_y - 1.0 and bb[3] <= cap_y0 - 0.5:
            text_bbs.append(bb)

    return graphic_bbs, text_bbs, ceiling_y


def run_auto_crop(
    pdf_path: Path,
    line_assets_path: Path,
    out_dir: Path,
    dpi: int = 220,
    body_min_pt: float = 9.4,
    skip_prefix: str = "",
) -> dict:
    pymupdf = require_pymupdf()
    assets = load_json_or_die(line_assets_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    figs_meta: list[dict] = []
    manifest_out: list[dict] = []
    sheets_items: list[tuple[str, Path]] = []
    skipped: list[dict] = []
    needs_review: list[dict] = []
    used_names: set[str] = set()

    with pymupdf.open(pdf_path) as doc:
        for fig in assets.get("figures", []):
            fid = fig["id"]
            if skip_prefix and fid.lower().startswith(skip_prefix.lower()):
                continue
            pno = fig["page"]
            page = doc[pno - 1]
            pw, ph = float(page.rect.width), float(page.rect.height)
            mid_x = pw * 0.5
            col = fig.get("col", "FULL")
            cap_x0, cap_y0, cap_x1, _ = fig["bbox"]
            td = page.get_text("dict")

            effective_col = col
            graphic_bbs, text_bbs, _ = _collect_bounds(page, td, effective_col, cap_y0, pw, mid_x, body_min_pt)

            # Check for a genuinely wide/spanning figure above a short left/right-aligned caption.
            # Exclude thin horizontal/vertical divider rules (height <= 12pt or width <= 12pt) so a
            # page-wide separator line above separate left/right figures never merges both columns.
            # NEVER bind an unrelated graphic sitting purely in the opposite column.
            if col in ("LEFT", "RIGHT"):
                full_graphics, full_texts, _ = _collect_bounds(page, td, "FULL", cap_y0, pw, mid_x, body_min_pt)
                spanning_graphics = [
                    bb for bb in full_graphics
                    if bb[0] < mid_x - 10.0
                    and bb[2] > mid_x + 10.0
                    and (bb[3] - bb[1]) > 12.0
                    and (bb[2] - bb[0]) > 24.0
                ]
                # Upgrade to FULL only if a real spanning figure sits directly above cap_y0 and either:
                # (a) no narrow-column graphics were found, or
                # (b) narrow-column graphics lie vertically inside/overlapping the spanning graphic
                #     (e.g. a legend swatch inside a wide plot), not separated by a gap below a divider rule.
                if spanning_graphics:
                    span_y0 = min(bb[1] for bb in spanning_graphics)
                    span_y1 = max(bb[3] for bb in spanning_graphics)
                    near_caption = (cap_y0 - span_y1) < 120.0
                    overlaps_narrow = bool(graphic_bbs) and any(
                        bb[3] > span_y0 + 2.0 and bb[1] < span_y1 - 2.0 for bb in graphic_bbs
                    )
                    if (not graphic_bbs and near_caption) or overlaps_narrow:
                        effective_col = "FULL"
                        span_x0 = min(bb[0] for bb in spanning_graphics)
                        span_x1 = max(bb[2] for bb in spanning_graphics)
                        band_top = span_y0 - 4.0
                        if graphic_bbs:
                            band_top = min(band_top, min(bb[1] for bb in graphic_bbs) - 2.0)
                        # Identify thin horizontal divider rules strictly above the spanning figure
                        # so subpanel labels above the figure are kept without pulling content above a divider.
                        divider_ys = [
                            (bb[1] + bb[3]) * 0.5
                            for bb in full_graphics
                            if bb[0] < mid_x - 10.0
                            and bb[2] > mid_x + 10.0
                            and (bb[3] - bb[1]) <= 3.0
                            and bb[3] < span_y0 - 1.0
                        ]
                        graphic_bbs = [
                            bb for bb in full_graphics
                            if bb[3] >= band_top and (bb[3] - bb[1] > 3.0 or bb[1] >= band_top)
                        ]
                        kept_texts: list[tuple[float, float, float, float]] = []
                        for tbb in full_texts:
                            if tbb[3] >= band_top:
                                kept_texts.append(tbb)
                                continue
                            # Include short subpanel/panel headers directly above the spanning figure
                            # (within 32 pt, horizontally aligned with the figure, and not separated by a divider rule).
                            gap_above = span_y0 - tbb[3]
                            if (
                                0.0 <= gap_above <= 32.0
                                and tbb[0] >= span_x0 - 20.0
                                and tbb[2] <= span_x1 + 20.0
                                and not any(tbb[3] <= dy <= span_y0 for dy in divider_ys)
                            ):
                                kept_texts.append(tbb)
                        text_bbs = kept_texts

            if not graphic_bbs:
                reason = "text_only_no_graphics" if text_bbs else "no_graphical_bounds"
                entry = {"id": fid, "page": pno, "col": col, "cap_y0": cap_y0, "reason": reason}
                skipped.append(entry)
                if text_bbs or fig.get("needs_review"):
                    needs_review.append(entry)
                print(f"SKIP {fid} (p.{pno}): {reason} above y={cap_y0:.1f}")
                continue

            all_bbs = graphic_bbs + text_bbs
            xs0 = [bb[0] for bb in all_bbs]
            ys0 = [bb[1] for bb in all_bbs]
            xs1 = [bb[2] for bb in all_bbs]
            ys1 = [bb[3] for bb in all_bbs]

            pad = 3.5
            rect = [
                round(max(36.0, min(xs0) - pad), 1),
                round(max(42.0, min(ys0) - pad), 1),
                round(min(pw - 36.0, max(xs1) + pad), 1),
                round(min(cap_y0 - 1.5, max(ys1) + pad), 1),
            ]
            if rect[2] <= rect[0] or rect[3] <= rect[1]:
                entry = {"id": fid, "page": pno, "col": effective_col, "rect": rect, "reason": "degenerate_rect"}
                skipped.append(entry)
                print(f"SKIP {fid} (p.{pno}): degenerate crop rect {rect}")
                continue

            base_name = re.sub(r"[^A-Za-z0-9_]+", "_", fid.lower()).strip("_") or f"fig_p{pno}"
            if base_name[0].isdigit():
                base_name = f"fig_{base_name}"
            safe_name = base_name
            if safe_name in used_names:
                safe_name = f"{base_name}_p{pno}"
                suffix = 2
                while safe_name in used_names:
                    safe_name = f"{base_name}_p{pno}_{suffix}"
                    suffix += 1
            used_names.add(safe_name)

            out_png = out_dir / f"{safe_name}.png"
            pix = page.get_pixmap(dpi=dpi, clip=pymupdf.Rect(*rect), alpha=False)
            pix.save(out_png)

            figs_meta.append({"id": fid, "name": safe_name, "page": pno, "col": effective_col, "rect": rect, "px": [pix.width, pix.height], "bytes": out_png.stat().st_size})
            manifest_out.append({"name": safe_name, "page": pno, "rect": rect, "dpi": dpi})
            sheets_items.append((f"{fid} (p.{pno}, {effective_col})", out_png))
            if fig.get("needs_review"):
                needs_review.append({"id": fid, "name": safe_name, "page": pno, "reason": fig.get("review_reason", "caption_needs_review")})
            print(f"Cropped {safe_name:12s} p.{pno:02d} {rect} -> {pix.width}x{pix.height} ({out_png.stat().st_size // 1024}KB)")

    (out_dir / "crop_manifest.json").write_text(json.dumps(manifest_out, indent=2), encoding="utf-8")
    sheets = build_contact_sheets(sheets_items, out_dir)
    total_bytes = sum(m["bytes"] for m in figs_meta)
    report = {
        "out_dir": str(out_dir),
        "manifest_path": str(out_dir / "crop_manifest.json"),
        "report_path": str(out_dir / "crop_report.json"),
        "cropped_count": len(figs_meta),
        "total_bytes": total_bytes,
        "contact_sheets": [str(s) for s in sheets],
        "skipped": skipped,
        "needs_review": needs_review,
    }
    (out_dir / "crop_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Total PNG MB: {total_bytes / (1024 * 1024):.2f} | Contact sheets: {[str(s) for s in sheets]}")
    if skipped or needs_review:
        print(f"Report: {out_dir / 'crop_report.json'} (skipped={len(skipped)}, needs_review={len(needs_review)})")
    return report


def run_manifest_crop(pdf_path: Path, manifest_path: Path, out_dir: Path) -> dict:
    pymupdf = require_pymupdf()
    Image = require_pillow()
    specs = load_json_or_die(manifest_path)
    if not isinstance(specs, list):
        raise ValueError("crop_manifest.json must be a JSON array of crop specs")

    items: list[tuple[str, Path]] = []
    total_bytes = 0

    with pymupdf.open(pdf_path) as doc:
        page_count = len(doc)
        # Validate all entries upfront so duplicate names, non-int pages, or off-page rects fail before writing.
        seen_names: set[str] = set()
        dups: list[str] = []
        validated: list[tuple[str, int, list[float], float, int]] = []
        for idx, sp in enumerate(specs):
            if not isinstance(sp, dict):
                raise ValueError(f"Manifest entry #{idx} must be an object")
            name = str(sp.get("name") or "").strip()
            if not name or not _SAFE_NAME_RE.fullmatch(name) or ".." in name:
                raise ValueError(f"Manifest entry #{idx} has invalid output name: {name!r}")
            if name in seen_names:
                dups.append(name)
            seen_names.add(name)

            raw_page = sp.get("page")
            if isinstance(raw_page, bool) or not isinstance(raw_page, int):
                raise ValueError(f"Manifest entry {name!r}: page must be an integer, got {raw_page!r}")
            pno = raw_page
            if not (1 <= pno <= page_count):
                raise ValueError(f"Manifest entry {name!r}: page {pno} out of range (1..{page_count})")

            rect = sp.get("rect")
            if not isinstance(rect, (list, tuple)) or len(rect) != 4:
                raise ValueError(f"Manifest entry {name!r}: rect must have 4 numbers [x0, y0, x1, y1]")
            coords: list[float] = []
            for v in rect:
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                    raise ValueError(f"Manifest entry {name!r}: rect coordinate must be a finite number, got {v!r}")
                coords.append(float(v))
            if coords[2] <= coords[0] or coords[3] <= coords[1]:
                raise ValueError(f"Manifest entry {name!r}: invalid rect {coords} (requires x1 > x0 and y1 > y0)")

            raw_scale = sp.get("scale", 0)
            if isinstance(raw_scale, bool) or not isinstance(raw_scale, (int, float)) or not math.isfinite(float(raw_scale)) or float(raw_scale) < 0:
                raise ValueError(f"Manifest entry {name!r}: invalid scale {raw_scale!r}")
            scale = float(raw_scale)

            raw_dpi = sp.get("dpi", 220)
            if isinstance(raw_dpi, bool) or not isinstance(raw_dpi, int) or raw_dpi <= 0:
                raise ValueError(f"Manifest entry {name!r}: dpi must be a positive integer, got {raw_dpi!r}")
            dpi = raw_dpi

            clip = pymupdf.Rect(*coords)
            page_rect = doc[pno - 1].rect
            inter = clip & page_rect
            zoom = scale if scale > 0 else (dpi / 72.0)
            if inter.is_empty or (inter.width * zoom) < 1.0 or (inter.height * zoom) < 1.0:
                raise ValueError(
                    f"Manifest entry {name!r}: rect {coords} produces an empty rendered region on page {pno} bounds {list(page_rect)}"
                )

            validated.append((name, pno, coords, scale, dpi))

        if dups:
            raise ValueError(f"Duplicate output names in manifest: {sorted(set(dups))}")

        out_dir.mkdir(parents=True, exist_ok=True)
        for name, pno, coords, scale, dpi in validated:
            page = doc[pno - 1]
            clip = pymupdf.Rect(*coords)
            if scale > 0:
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False)
            else:
                pix = page.get_pixmap(dpi=dpi, clip=clip, alpha=False)
            out_png = out_dir / f"{name}.png"
            Image.frombytes("RGB", [pix.width, pix.height], pix.samples).save(out_png, format="PNG", optimize=True)
            sz = out_png.stat().st_size
            total_bytes += sz
            items.append((f"{name} (p.{pno})", out_png))
            print(f"Cropped {name:18s} p.{pno:02d} {pix.width}x{pix.height} bytes={sz:,}")

    sheets = build_contact_sheets(items, out_dir)
    print(f"Total PNG bytes: {total_bytes:,} | Contact sheets: {[str(s) for s in sheets]}")
    return {
        "out_dir": str(out_dir),
        "cropped_count": len(items),
        "total_bytes": total_bytes,
        "contact_sheets": [str(s) for s in sheets],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Crop figures/icons from PDF and generate verification contact sheets.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    ap_a = sub.add_parser("auto", help="Heuristic auto-crop from inspect_pdf.py line_assets.json")
    ap_a.add_argument("--pdf", required=True, type=Path)
    ap_a.add_argument("--assets", required=True, type=Path, help="Path to line_assets.json")
    ap_a.add_argument("--out", required=True, type=Path)
    ap_a.add_argument("--dpi", type=int, default=220)
    ap_a.add_argument("--body-min-pt", type=float, default=9.4)
    ap_a.add_argument("--skip-prefix", default="", help="Optional caption prefix to handle separately (e.g. 'Figure H.')")

    ap_m = sub.add_parser("manifest", help="Exact re-crop from an edited crop_manifest.json")
    ap_m.add_argument("--pdf", required=True, type=Path)
    ap_m.add_argument("--manifest", required=True, type=Path)
    ap_m.add_argument("--out", required=True, type=Path)

    args = ap.parse_args()
    if args.cmd == "auto":
        run_auto_crop(args.pdf.resolve(), args.assets.resolve(), args.out.resolve(), args.dpi, args.body_min_pt, args.skip_prefix)
    elif args.cmd == "manifest":
        run_manifest_crop(args.pdf.resolve(), args.manifest.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
