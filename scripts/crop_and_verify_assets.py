#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 3: Heuristic or manifest-driven figure/icon cropping + automatic visual contact sheet generator."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

try:
    from . import require_pymupdf, require_pillow, load_json_or_die
except ImportError:
    from pathlib import Path as _P
    import sys as _sys

    _sys.path.insert(0, str(_P(__file__).resolve().parent))
    from __init__ import require_pymupdf, require_pillow, load_json_or_die  # type: ignore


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
            im = Image.open(fp).convert("RGB")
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
    if re.match(r"^(Figure|Fig\.?|Table|Algorithm)\s+[A-Z0-9]+(?:\.[0-9]+)?\s*[:.]", txt):
        return True
    # Body prose usually uses regular/bold serif or sans at standard body font size; chart labels are smaller or short
    if size >= body_min_pt and len(txt.split()) >= 5 and ("Bold" in font0 or "Regu" in font0 or "CMR" in font0 or "Nimbus" in font0 or "Times" in font0):
        return True
    return False


def run_auto_crop(
    pdf_path: Path,
    line_assets_path: Path,
    out_dir: Path,
    dpi: int = 220,
    body_min_pt: float = 9.4,
    skip_prefix: str = "",
) -> None:
    pymupdf = require_pymupdf()
    doc = pymupdf.open(pdf_path)
    assets = load_json_or_die(line_assets_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    figs_meta: list[dict] = []
    manifest_out: list[dict] = []
    sheets_items: list[tuple[str, Path]] = []

    for fig in assets.get("figures", []):
        fid = fig["id"]
        if skip_prefix and fid.startswith(skip_prefix):
            continue
        pno = fig["page"]
        page = doc[pno - 1]
        pw, ph = float(page.rect.width), float(page.rect.height)
        mid_x = pw * 0.5
        col = fig.get("col", "FULL")
        cap_y0 = fig["bbox"][1]
        td = page.get_text("dict")

        # 1. Detect prose/caption ceiling above cap_y0 in this column
        ceiling_y = 48.0
        col_lines = []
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

        # 2. Union visual elements (images, drawings, chart text labels) strictly in [ceiling_y, cap_y0)
        xs0, ys0, xs1, ys1 = [], [], [], []
        for im in page.get_image_info(xrefs=True):
            bb = tuple(im["bbox"])
            if bb[1] >= ceiling_y - 3.0 and bb[3] <= cap_y0 + 2.0 and col_filter(bb, col, mid_x):
                xs0.append(bb[0]); ys0.append(bb[1]); xs1.append(bb[2]); ys1.append(bb[3])
        for dr in page.get_drawings():
            bb = tuple(dr["rect"])
            if bb[3] - bb[1] < 0.3 and bb[2] - bb[0] > pw * 0.65 and bb[1] < 65.0:
                continue
            if bb[1] >= ceiling_y - 3.0 and bb[3] <= cap_y0 + 2.0 and col_filter(bb, col, mid_x):
                xs0.append(bb[0]); ys0.append(bb[1]); xs1.append(bb[2]); ys1.append(bb[3])
        for ln in col_lines:
            bb = ln["bbox"]
            if bb[1] >= ceiling_y - 1.0 and bb[3] <= cap_y0 - 0.5:
                xs0.append(bb[0]); ys0.append(bb[1]); xs1.append(bb[2]); ys1.append(bb[3])

        if not xs0:
            print(f"SKIP {fid} (p.{pno}): no graphical bounds detected above y={cap_y0:.1f}")
            continue

        pad = 3.5
        rect = [
            round(max(36.0, min(xs0) - pad), 1),
            round(max(42.0, min(ys0) - pad), 1),
            round(min(pw - 36.0, max(xs1) + pad), 1),
            round(min(cap_y0 - 1.5, max(ys1) + pad), 1),
        ]
        safe_name = re.sub(r"[^A-Za-z0-9_]+", "_", fid.lower()).strip("_")
        out_png = out_dir / f"{safe_name}.png"
        pix = page.get_pixmap(dpi=dpi, clip=pymupdf.Rect(*rect), alpha=False)
        pix.save(out_png)

        figs_meta.append({"id": fid, "name": safe_name, "page": pno, "col": col, "rect": rect, "px": [pix.width, pix.height], "bytes": out_png.stat().st_size})
        manifest_out.append({"name": safe_name, "page": pno, "rect": rect, "dpi": dpi})
        sheets_items.append((f"{fid} (p.{pno}, {col})", out_png))
        print(f"Cropped {safe_name:12s} p.{pno:02d} {rect} -> {pix.width}x{pix.height} ({out_png.stat().st_size // 1024}KB)")

    (out_dir / "crop_manifest.json").write_text(json.dumps(manifest_out, indent=2), encoding="utf-8")
    sheets = build_contact_sheets(sheets_items, out_dir)
    total_bytes = sum(m["bytes"] for m in figs_meta)
    print(f"Total PNG MB: {total_bytes / (1024 * 1024):.2f} | Contact sheets: {[str(s) for s in sheets]}")
    return {
        "out_dir": str(out_dir),
        "manifest_path": str(out_dir / "crop_manifest.json"),
        "cropped_count": len(figs_meta),
        "total_bytes": total_bytes,
        "contact_sheets": [str(s) for s in sheets],
    }


def run_manifest_crop(pdf_path: Path, manifest_path: Path, out_dir: Path) -> dict:
    pymupdf = require_pymupdf()
    Image = require_pillow()
    doc = pymupdf.open(pdf_path)
    specs = load_json_or_die(manifest_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    items: list[tuple[str, Path]] = []
    total_bytes = 0

    for sp in specs:
        name = sp["name"]
        pno = int(sp["page"])
        rect = sp["rect"]
        scale = float(sp.get("scale", 0))
        dpi = int(sp.get("dpi", 220))
        page = doc[pno - 1]
        clip = pymupdf.Rect(*rect)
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
