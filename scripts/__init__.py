# -*- coding: utf-8 -*-
"""Shared helpers for the paper-to-zh-html skill scripts."""

from __future__ import annotations

import importlib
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


def load_json_or_die(path: Path):
    import json

    if not path.exists():
        sys.stderr.write(f"ERROR: File not found: {path}\n")
        raise SystemExit(2)
    return json.loads(path.read_text(encoding="utf-8"))
