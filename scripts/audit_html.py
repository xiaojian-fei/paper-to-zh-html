#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 5: Automated QA validator for offline translated HTML editions (CSP, DOM, images, tables, JS)."""

from __future__ import annotations

import argparse
import base64
import io
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

try:
    from . import require_pillow
except ImportError:
    from pathlib import Path as _P
    import sys as _sys

    _sys.path.insert(0, str(_P(__file__).resolve().parent))
    from __init__ import require_pillow  # type: ignore

CSP_EXPECTED = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "img-src data:; base-uri 'none'; form-action 'none'"
)


class AuditParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.hrefs: list[str] = []
        self.imgs: list[str] = []
        self.tables: list[list[list[tuple[int, int]]]] = []
        self.in_table = False
        self.cur_rows: list[list[tuple[int, int]]] = []
        self.in_row = False
        self.cur_cells: list[tuple[int, int]] = []
        self.orig_toggles = 0
        self.refs = 0
        self.in_refs = False
        self.in_script = False
        self.scripts: list[str] = []
        self.cur_script: list[str] = []
        self.in_body = False
        self.pre_depth = 0
        self.code_depth = 0
        self.stray_tags: list[str] = []
        self.html_lang: str = ""
        self.html_dir: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        ad = dict(attrs)
        if tag == "html":
            self.html_lang = ad.get("lang") or ""
            self.html_dir = ad.get("dir") or ""
        if "id" in ad and ad["id"] is not None:
            self.ids.append(ad["id"])
        if tag == "a" and ad.get("href"):
            self.hrefs.append(ad["href"] or "")
        if tag == "img":
            self.imgs.append(ad.get("src") or "")
        if tag == "table":
            self.in_table = True
            self.cur_rows = []
        elif tag == "tr" and self.in_table:
            self.in_row = True
            self.cur_cells = []
        elif tag in ("td", "th") and self.in_row:
            self.cur_cells.append((int(ad.get("colspan") or 1), int(ad.get("rowspan") or 1)))
        if tag == "details" and "orig-toggle" in (ad.get("class") or ""):
            self.orig_toggles += 1
        if tag == "ol" and "ref-list" in (ad.get("class") or ""):
            self.in_refs = True
        if tag == "li" and self.in_refs:
            self.refs += 1
        if tag == "script":
            self.in_script = True
            self.cur_script = []
        if tag == "body":
            self.in_body = True
        if tag == "pre":
            self.pre_depth += 1
        if tag == "code":
            self.code_depth += 1
        if self.in_body and self.pre_depth == 0 and self.code_depth == 0 and tag in (
            "thoughts", "thought", "think", "action", "execution-feedback"
        ):
            self.stray_tags.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self.in_table:
            self.tables.append(self.cur_rows)
            self.in_table = False
        elif tag == "tr" and self.in_row:
            self.cur_rows.append(self.cur_cells)
            self.in_row = False
        elif tag == "ol" and self.in_refs:
            self.in_refs = False
        elif tag == "script" and self.in_script:
            self.scripts.append("".join(self.cur_script))
            self.in_script = False
        elif tag == "pre" and self.pre_depth > 0:
            self.pre_depth -= 1
        elif tag == "code" and self.code_depth > 0:
            self.code_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.in_script:
            self.cur_script.append(data)


def audit_report(
    html_path: Path,
    expect_tables: int = -1,
    expect_toggles: int = -1,
    expect_refs: int = -1,
    expect_unique_imgs: int = -1,
) -> tuple[int, dict]:
    text = html_path.read_text(encoding="utf-8")
    ap = AuditParser()
    ap.feed(text)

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
            im = Image.open(io.BytesIO(raw))
            im.verify()
        except Exception as exc:
            bad_imgs.append(str(exc))

    bad_tbls: list[tuple[int, str]] = []
    for tidx, rows in enumerate(ap.tables):
        if not rows:
            bad_tbls.append((tidx, "empty table"))
            continue
        occ: dict[tuple[int, int], bool] = {}
        for r_i, row in enumerate(rows):
            c_i = 0
            for cs, rs in row:
                while (r_i, c_i) in occ:
                    c_i += 1
                for dr in range(rs):
                    for dc in range(cs):
                        if (r_i + dr, c_i + dc) in occ:
                            bad_tbls.append((tidx, f"overlap at ({r_i + dr},{c_i + dc})"))
                        occ[(r_i + dr, c_i + dc)] = True
                c_i += cs
        mr = max(r for r, _ in occ) + 1
        mc = max(c for _, c in occ) + 1
        gaps = [(r, c) for r in range(mr) for c in range(mc) if (r, c) not in occ]
        if gaps:
            bad_tbls.append((tidx, f"grid gaps={gaps[:4]}"))

    body = text.split("<body>", 1)[1].split("<script>", 1)[0] if "<body>" in text else text
    dbl_braces = len(re.findall(r'\{\{(?!\s*"result")', body))
    lit_bs_dollar = body.count(chr(92) + chr(36))
    csp_ok = CSP_EXPECTED in text

    js_failures: list[str] = []
    node_bin = shutil.which("node")
    if node_bin:
        for idx, sc in enumerate(ap.scripts):
            res = subprocess.run([node_bin, "--check"], input=sc, text=True, capture_output=True)
            if res.returncode != 0:
                js_failures.append(f"script#{idx}: {res.stderr.strip()}")
    else:
        print("WARN: 'node' not found on PATH; skipping JS syntax check.")

    print(f"AUDIT: {html_path} ({html_path.stat().st_size:,} bytes)")
    print(f"  LANG={ap.html_lang or 'UNSET'} DIR={ap.html_dir or 'ltr'} CSP_PRESENT={csp_ok} DUPLICATES={dups} BROKEN_ANCHORS={broken_anchors}")
    print(f"  IMG_TAGS={len(ap.imgs)} UNIQUE_IMGS={len(set(ap.imgs))} EXT_BAD={ext_bad} BAD_IMGS={bad_imgs}")
    print(f"  TABLES={len(ap.tables)} BAD_GRID_TABLES={bad_tbls}")
    print(f"  ORIG_TOGGLES={ap.orig_toggles} REFS={ap.refs} STRAY_XML={ap.stray_tags}")
    print(f"  DOUBLE_BRACES={dbl_braces} BACKSLASH_DOLLARS={lit_bs_dollar} JS_FAILURES={js_failures}")

    ok = True
    checks = [
        ("CSP missing", csp_ok),
        ("Duplicate IDs", not dups),
        ("Broken anchors", not broken_anchors),
        ("External media found", not ext_bad),
        ("Corrupt images", not bad_imgs),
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
            sys.stderr.write(f"FAIL: {msg}\n")
            failures.append(msg)
            ok = False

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
        "bad_grid_tables": bad_tbls,
        "orig_toggles": ap.orig_toggles,
        "refs": ap.refs,
        "stray_xml": ap.stray_tags,
        "double_braces": dbl_braces,
        "backslash_dollars": lit_bs_dollar,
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
    ap = argparse.ArgumentParser(description="Validate an offline translated Chinese HTML paper edition.")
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
