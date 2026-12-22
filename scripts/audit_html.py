#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 5: Automated QA validator for offline interactive HTML editions (CSP, DOM, images, tables, JS)."""

from __future__ import annotations

import argparse
import base64
import importlib
import io
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

CSP_EXPECTED = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src data:; base-uri 'none'; form-action 'none'"
)
_STRAY_XML_TAGS = frozenset({"thoughts", "thought", "think", "action", "execution-feedback"})
_BLOCK_BREAK_TAGS = frozenset({
    "p", "div", "section", "article", "header", "footer", "aside", "main", "nav",
    "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol", "dl", "dt", "dd",
    "tr", "td", "th", "caption", "figure", "figcaption", "blockquote", "pre",
    "details", "summary", "br", "hr",
})
_ASCII_UINT_RE = re.compile(r"^[0-9]+$")
_MAX_GRID_CELLS = 200_000


def require_pillow():
    """Import and return PIL.Image with clear install guidance if absent."""
    try:
        return importlib.import_module("PIL.Image")
    except ImportError as exc:
        sys.stderr.write(
            "ERROR: Pillow ('pillow') is required for image verification.\n"
            "Install with:  pip install pymupdf pillow\n"
            "Or run via uv: uv run --with pymupdf --with pillow python3 <script.py> ...\n"
        )
        raise SystemExit(2) from exc


class AuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.hrefs: list[str] = []
        self.imgs: list[str] = []
        # Each completed table is a list of (group_id, cells) rows.
        self.tables: list[list[tuple[int, list[tuple[int, int]]]]] = []
        self._table_stack: list[list[tuple[int, list[tuple[int, int]]]]] = []
        self._row_stack: list[tuple[int, list[tuple[int, int]]] | None] = []
        self._group_counter_stack: list[int] = []
        self._cur_group_stack: list[int] = []
        self.bad_span_attrs: list[str] = []
        self.unclosed_tables = 0
        self.orig_toggles = 0
        self.refs = 0
        self.in_refs = False
        self.in_script = False
        self.in_style = False
        self.scripts: list[str] = []
        self.cur_script: list[str] = []
        self.in_body = False
        self.pre_depth = 0
        self.code_depth = 0
        self.orig_pre_stack: list[bool] = []
        self.prose_chunks: list[str] = []
        self.non_orig_body_chunks: list[str] = []
        self.stray_tags: list[str] = []
        self.html_lang: str = ""
        self.html_dir: str = ""
        self.csp_values: list[str] = []

    def _parse_span(self, attrs: dict[str, str | None], name: str, min_val: int, max_val: int) -> int:
        if name not in attrs:
            return 1
        raw = attrs[name]
        if raw is None or not _ASCII_UINT_RE.fullmatch(raw):
            self.bad_span_attrs.append(f"{name}={raw!r}")
            return 1
        val = int(raw)
        if val < min_val or val > max_val:
            self.bad_span_attrs.append(f"{name}={raw!r}")
            return 1
        return val

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = dict(attrs)
        if tag == "html":
            self.html_lang = ad.get("lang") or ""
            self.html_dir = ad.get("dir") or ""
        if tag == "meta" and (ad.get("http-equiv") or "").strip().lower() == "content-security-policy":
            self.csp_values.append((ad.get("content") or "").strip())
        if "id" in ad and ad["id"] is not None:
            self.ids.append(ad["id"])
        if tag == "a" and ad.get("href"):
            self.hrefs.append(ad["href"] or "")
        if tag == "img":
            self.imgs.append(ad.get("src") or "")
        if tag == "table":
            self._table_stack.append([])
            self._row_stack.append(None)
            self._group_counter_stack.append(0)
            self._cur_group_stack.append(0)
        elif tag in ("thead", "tbody", "tfoot") and self._table_stack:
            if self._row_stack[-1] is not None:
                self._table_stack[-1].append(self._row_stack[-1])
                self._row_stack[-1] = None
            self._group_counter_stack[-1] += 1
            self._cur_group_stack[-1] = self._group_counter_stack[-1]
        elif tag == "tr" and self._table_stack:
            if self._row_stack[-1] is not None:
                self._table_stack[-1].append(self._row_stack[-1])
            self._row_stack[-1] = (self._cur_group_stack[-1], [])
        elif tag in ("td", "th") and self._row_stack and self._row_stack[-1] is not None:
            cs = self._parse_span(ad, "colspan", 1, 1000)
            rs = self._parse_span(ad, "rowspan", 0, 65534)
            self._row_stack[-1][1].append((cs, rs))
        if tag == "details" and "orig-toggle" in (ad.get("class") or "").split():
            self.orig_toggles += 1
        if tag == "ol" and "ref-list" in (ad.get("class") or "").split():
            self.in_refs = True
        if tag == "li" and self.in_refs:
            self.refs += 1
        if tag == "script":
            self.in_script = True
            self.cur_script = []
        if tag == "style":
            self.in_style = True
        if tag == "body":
            self.in_body = True
        if self.in_body and tag in _BLOCK_BREAK_TAGS:
            self.prose_chunks.append("\n")
            self.non_orig_body_chunks.append("\n")
        if tag == "pre":
            self.pre_depth += 1
            cls_tokens = (ad.get("class") or "").split()
            self.orig_pre_stack.append("orig-pre" in cls_tokens)
        if tag == "code":
            self.code_depth += 1
        if self.in_body and tag in _STRAY_XML_TAGS:
            self.stray_tags.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.in_body and tag in _BLOCK_BREAK_TAGS:
            self.prose_chunks.append("\n")
            self.non_orig_body_chunks.append("\n")
        if tag == "table" and self._table_stack:
            if self._row_stack[-1] is not None:
                self._table_stack[-1].append(self._row_stack[-1])
            self.tables.append(self._table_stack.pop())
            self._row_stack.pop()
            self._group_counter_stack.pop()
            self._cur_group_stack.pop()
        elif tag in ("thead", "tbody", "tfoot") and self._table_stack:
            if self._row_stack[-1] is not None:
                self._table_stack[-1].append(self._row_stack[-1])
                self._row_stack[-1] = None
            self._group_counter_stack[-1] += 1
            self._cur_group_stack[-1] = self._group_counter_stack[-1]
        elif tag == "tr" and self._row_stack and self._row_stack[-1] is not None:
            self._table_stack[-1].append(self._row_stack[-1])
            self._row_stack[-1] = None
        elif tag == "ol" and self.in_refs:
            self.in_refs = False
        elif tag == "script" and self.in_script:
            self.scripts.append("".join(self.cur_script))
            self.in_script = False
        elif tag == "style" and self.in_style:
            self.in_style = False
        elif tag == "body":
            self.in_body = False
        elif tag == "pre" and self.pre_depth > 0:
            self.pre_depth -= 1
            if self.orig_pre_stack:
                self.orig_pre_stack.pop()
        elif tag == "code" and self.code_depth > 0:
            self.code_depth -= 1
        if self.in_body and tag in _STRAY_XML_TAGS:
            self.stray_tags.append(f"/{tag}")

    def handle_data(self, data: str) -> None:
        if self.in_script:
            self.cur_script.append(data)
            return
        if self.in_style or not self.in_body:
            return
        in_orig_pre = any(self.orig_pre_stack)
        if not in_orig_pre:
            self.non_orig_body_chunks.append(data)
            if self.code_depth == 0:
                self.prose_chunks.append(data)

    def close(self) -> None:
        super().close()
        self.unclosed_tables = len(self._table_stack)


def _audit_table_grid(tidx: int, rows: list[tuple[int, list[tuple[int, int]]]]) -> list[tuple[int, str]]:
    """Verify strict rectangular coverage with HTML5 row-group-scoped rowspan=0 and empty-row detection."""
    errs: list[tuple[int, str]] = []
    if not rows:
        return [(tidx, "empty table")]

    # Compute last row index (inclusive) for each row group so rowspan=0 spans strictly within its row group.
    group_last_row: dict[int, int] = {}
    for r_i, (gid, _) in enumerate(rows):
        group_last_row[gid] = r_i

    occ: dict[tuple[int, int], bool] = {}
    total_marked = 0
    for r_i, (gid, row) in enumerate(rows):
        if not row:
            errs.append((tidx, f"empty row at row {r_i}"))
            continue
        c_i = 0
        for cs, rs in row:
            while (r_i, c_i) in occ:
                c_i += 1
            eff_rs = (group_last_row[gid] - r_i + 1) if rs == 0 else rs
            if r_i + eff_rs - 1 > group_last_row[gid]:
                errs.append((tidx, f"rowspan crosses row group at row {r_i}, col {c_i}"))
            total_marked += cs * eff_rs
            if total_marked > _MAX_GRID_CELLS:
                errs.append((tidx, f"table grid exceeds {_MAX_GRID_CELLS} cell verification limit"))
                return errs
            for dr in range(eff_rs):
                for dc in range(cs):
                    if (r_i + dr, c_i + dc) in occ:
                        errs.append((tidx, f"overlap at ({r_i + dr},{c_i + dc})"))
                    occ[(r_i + dr, c_i + dc)] = True
            c_i += cs

    if not occ:
        errs.append((tidx, "table has no cells"))
        return errs

    mr = max(len(rows), max(r for r, _ in occ) + 1)
    mc = max(c for _, c in occ) + 1
    if mr * mc > _MAX_GRID_CELLS:
        errs.append((tidx, f"table bounding grid {mr}x{mc} exceeds {_MAX_GRID_CELLS} cells"))
        return errs
    gaps = [(r, c) for r in range(mr) for c in range(mc) if (r, c) not in occ]
    if gaps:
        errs.append((tidx, f"grid gaps={gaps[:4]}"))
    return errs


def audit_report(
    html_path: Path,
    expect_tables: int = -1,
    expect_toggles: int = -1,
    expect_refs: int = -1,
    expect_unique_imgs: int = -1,
    *,
    quiet: bool = False,
) -> tuple[int, dict]:
    text = html_path.read_text(encoding="utf-8")
    ap = AuditParser()
    ap.feed(text)
    ap.close()

    seen: set[str] = set()
    dups: list[str] = []
    for i in ap.ids:
        if i in seen:
            dups.append(i)
        seen.add(i)

    broken_anchors = [h for h in ap.hrefs if h.startswith("#") and h[1:] not in seen]
    ext_bad = [s[:80] for s in ap.imgs if not re.match(r"^data:image/(?:png|jpeg|webp|gif|svg\+xml);base64,", s)]

    Image = require_pillow()
    bad_imgs: list[str] = []
    for u in set(ap.imgs):
        if u.startswith("data:image/svg"):
            continue
        try:
            raw = base64.b64decode(u.split(",", 1)[1])
            with Image.open(io.BytesIO(raw)) as im:
                im.verify()
        except Exception as exc:
            bad_imgs.append(str(exc))

    bad_tbls: list[tuple[int, str]] = []
    for tidx, rows in enumerate(ap.tables):
        bad_tbls.extend(_audit_table_grid(tidx, rows))
    if ap.unclosed_tables > 0:
        bad_tbls.append((-1, f"{ap.unclosed_tables} unclosed <table> tag(s)"))

    prose_body = "".join(ap.prose_chunks)
    non_orig_body = "".join(ap.non_orig_body_chunks)
    dbl_braces = len(re.findall(r'\{\{(?!\s*"result")', prose_body))
    lit_bs_dollar = non_orig_body.count(chr(92) + chr(36))
    csp_ok = any(val == CSP_EXPECTED for val in ap.csp_values)
    lang_ok = bool(ap.html_lang.strip())

    js_failures: list[str] = []
    js_checked = False
    js_skipped_reason: str | None = None
    node_bin = shutil.which("node")
    if node_bin:
        js_checked = True
        for idx, sc in enumerate(ap.scripts):
            res = subprocess.run([node_bin, "--check"], input=sc, text=True, capture_output=True)
            if res.returncode != 0:
                js_failures.append(f"script#{idx}: {res.stderr.strip()}")
    else:
        js_skipped_reason = "node binary not found on PATH"
        if not quiet:
            print("WARN: 'node' not found on PATH; skipping JS syntax check.")

    if not quiet:
        print(f"AUDIT: {html_path} ({html_path.stat().st_size:,} bytes)")
        print(f"  LANG={ap.html_lang or 'UNSET'} DIR={ap.html_dir or 'ltr'} CSP_PRESENT={csp_ok} DUPLICATES={dups} BROKEN_ANCHORS={broken_anchors}")
        print(f"  IMG_TAGS={len(ap.imgs)} UNIQUE_IMGS={len(set(ap.imgs))} EXT_BAD={ext_bad} BAD_IMGS={bad_imgs}")
        print(f"  TABLES={len(ap.tables)} BAD_GRID_TABLES={bad_tbls} BAD_SPAN_ATTRS={ap.bad_span_attrs}")
        print(f"  ORIG_TOGGLES={ap.orig_toggles} REFS={ap.refs} STRAY_XML={ap.stray_tags}")
        print(f"  DOUBLE_BRACES={dbl_braces} BACKSLASH_DOLLARS={lit_bs_dollar} JS_CHECKED={js_checked} JS_FAILURES={js_failures}")

    ok = True
    checks = [
        ("HTML lang attribute missing", lang_ok),
        ("CSP meta tag missing or modified", csp_ok),
        ("Duplicate IDs", not dups),
        ("Broken anchors", not broken_anchors),
        ("External media found", not ext_bad),
        ("Corrupt images", not bad_imgs),
        ("Invalid table span attributes", not ap.bad_span_attrs),
        ("Malformed table grids", not bad_tbls),
        ("Stray unescaped XML tags", not ap.stray_tags),
        ("Stray double braces", dbl_braces == 0),
        ("Literal backslash dollar", lit_bs_dollar == 0),
        ("JS syntax errors", not js_failures),
    ]
    if expect_tables >= 0:
        checks.append((f"Expected {expect_tables} tables, got {len(ap.tables)}", len(ap.tables) == expect_tables))
    if expect_toggles >= 0:
        checks.append((f"Expected {expect_toggles} orig toggles, got {ap.orig_toggles}", ap.orig_toggles == expect_toggles))
    if expect_refs >= 0:
        checks.append((f"Expected {expect_refs} refs, got {ap.refs}", ap.refs == expect_refs))
    if expect_unique_imgs >= 0:
        checks.append((f"Expected {expect_unique_imgs} unique images, got {len(set(ap.imgs))}", len(set(ap.imgs)) == expect_unique_imgs))

    failures = []
    for msg, cond in checks:
        if not cond:
            if not quiet:
                sys.stderr.write(f"FAIL: {msg}\n")
            failures.append(msg)
            ok = False

    if not quiet:
        print("RESULT:", "PASS" if ok else "FAIL")
    report = {
        "html_path": str(html_path),
        "bytes": html_path.stat().st_size,
        "result": "PASS" if ok else "FAIL",
        "html_lang": ap.html_lang,
        "html_dir": ap.html_dir or "ltr",
        "csp_present": csp_ok,
        "duplicate_ids": dups,
        "broken_anchors": broken_anchors,
        "img_tags": len(ap.imgs),
        "unique_imgs": len(set(ap.imgs)),
        "external_media_bad": ext_bad,
        "bad_imgs": bad_imgs,
        "tables": len(ap.tables),
        "bad_span_attrs": ap.bad_span_attrs,
        "bad_grid_tables": bad_tbls,
        "orig_toggles": ap.orig_toggles,
        "refs": ap.refs,
        "stray_xml": ap.stray_tags,
        "double_braces": dbl_braces,
        "backslash_dollars": lit_bs_dollar,
        "js_checked": js_checked,
        "js_skipped_reason": js_skipped_reason,
        "js_failures": js_failures,
        "failures": failures,
    }
    return (0 if ok else 1), report


def audit_file(
    html_path: Path,
    expect_tables: int = -1,
    expect_toggles: int = -1,
    expect_refs: int = -1,
    expect_unique_imgs: int = -1,
) -> int:
    code, _ = audit_report(html_path, expect_tables, expect_toggles, expect_refs, expect_unique_imgs)
    return code


def main() -> None:
    ap = argparse.ArgumentParser(description="Validate an offline interactive HTML paper reading edition.")
    ap.add_argument("--html", required=True, type=Path)
    ap.add_argument("--expect-tables", type=int, default=-1)
    ap.add_argument("--expect-toggles", type=int, default=-1)
    ap.add_argument("--expect-refs", type=int, default=-1)
    ap.add_argument("--expect-unique-imgs", type=int, default=-1)
    args = ap.parse_args()
    raise SystemExit(
        audit_file(
            args.html.resolve(),
            expect_tables=args.expect_tables,
            expect_toggles=args.expect_toggles,
            expect_refs=args.expect_refs,
            expect_unique_imgs=args.expect_unique_imgs,
        )
    )


if __name__ == "__main__":
    main()
