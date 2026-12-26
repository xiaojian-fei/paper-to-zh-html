#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage (and optionally zip) platform-compliant skill distributions from a single source of truth.

Targets:
  - agensi:        12-file pure-text standalone bundle where every script runs in isolation
                   without sibling imports (matching Agensi's single-temp-file agent loader).
  - workbuddy:     Full text-only skill folder with WorkBuddy Open Platform required top-level
                   SKILL.md frontmatter fields + manifest.json.
  - skillexchange: Full text-only skill folder ready for local inspection / archive packaging.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "paper-to-zh-html"
SKILL_VERSION = "1.2.0"
SKILL_AUTHOR = "xiaojian-fei"

STANDALONE_SCRIPTS = (
    "scripts/inspect_pdf.py",
    "scripts/extract_tables_and_boxes.py",
    "scripts/crop_and_verify_assets.py",
    "scripts/audit_html.py",
)

FULL_SCRIPTS = (
    "scripts/__init__.py",
    "scripts/inspect_pdf.py",
    "scripts/extract_tables_and_boxes.py",
    "scripts/crop_and_verify_assets.py",
    "scripts/source_notes.py",
    "scripts/html_theme.py",
    "scripts/audit_html.py",
    "scripts/build_html.py",
    "scripts/mcp_server.py",
)

REFERENCES = (
    "references/build-spec.md",
    "references/layout-and-cropping.md",
    "references/pedagogy-and-translation.md",
    "references/prompt-cards-and-refs.md",
)

WORKBUDDY_REQUIRED_TOP_KEYS = (
    "name",
    "display_name",
    "display_name_en",
    "description",
    "description_zh",
    "description_en",
    "version",
    "author",
)


def _strip_module_boilerplate(src: str, *, drop_main: bool = False) -> str:
    """Strip shebang, coding cookie, future imports, relative/sibling imports, and optional CLI main()."""
    lines = src.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines) and (lines[i].startswith("#!") or "coding:" in lines[i] or not lines[i].strip()):
        i += 1
    if i < len(lines) and lines[i].lstrip().startswith(('"""', "'''")):
        quote = lines[i].lstrip()[:3]
        if lines[i].count(quote) >= 2 and len(lines[i].strip()) > 3:
            i += 1
        else:
            i += 1
            while i < len(lines) and quote not in lines[i]:
                i += 1
            i += 1

    skip_block_indent: int | None = None
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if skip_block_indent is not None:
            if not stripped:
                i += 1
                continue
            indent = len(line) - len(line.lstrip())
            if indent > skip_block_indent or stripped.startswith(("except", "else:")):
                i += 1
                continue
            skip_block_indent = None

        if stripped == "from __future__ import annotations":
            i += 1
            continue

        if stripped.startswith("if __package__:"):
            skip_block_indent = len(line) - len(line.lstrip())
            i += 1
            continue
        if stripped.startswith("try:") and i + 1 < len(lines) and "from .source_notes" in lines[i + 1]:
            skip_block_indent = len(line) - len(line.lstrip())
            i += 1
            continue

        if drop_main and (stripped.startswith("def main(") or stripped == 'if __name__ == "__main__":'):
            break

        out.append(line)
        i += 1

    return "\n".join(out).strip()


def build_standalone_build_html() -> str:
    """Generate a single-file standalone scripts/build_html.py containing source_notes, html_theme, and audit_html."""
    source_notes_src = _strip_module_boilerplate((REPO_ROOT / "scripts/source_notes.py").read_text(encoding="utf-8"))
    html_theme_src = _strip_module_boilerplate((REPO_ROOT / "scripts/html_theme.py").read_text(encoding="utf-8"))
    audit_html_src = _strip_module_boilerplate(
        (REPO_ROOT / "scripts/audit_html.py").read_text(encoding="utf-8"), drop_main=True
    )
    build_html_src = _strip_module_boilerplate((REPO_ROOT / "scripts/build_html.py").read_text(encoding="utf-8"))

    bundle = (
        "#!/usr/bin/env python3\n"
        "# -*- coding: utf-8 -*-\n"
        '"""Step 4 (Standalone Agensi Edition): Self-contained offline HTML reading edition builder.\n'
        "\n"
        "Generated from scripts/{source_notes,html_theme,audit_html,build_html}.py so this script\n"
        "executes cleanly when loaded into an isolated temporary file with zero sibling imports.\n"
        '"""\n\n'
        "from __future__ import annotations\n\n"
        "# --- Bundled module: source_notes.py ---\n"
        f"{source_notes_src}\n\n"
        "# --- Bundled module: html_theme.py ---\n"
        f"{html_theme_src}\n\n"
        "# --- Bundled module: audit_html.py ---\n"
        f"{audit_html_src}\n\n"
        "# --- Bundled module: build_html.py ---\n"
        f"{build_html_src}\n"
    )
    ast.parse(bundle)
    return bundle


def _market_skill_md() -> str:
    """Keep Codex-compatible metadata locally and expose compatibility to marketplace loaders."""
    src = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
    return re.sub(r"(?m)^metadata:\n  compatibility: (.+)$", r"compatibility: \1\nmetadata:", src, count=1)


def build_agensi_skill_md() -> str:
    """Produce Agensi-specific SKILL.md matching the 12-file standalone package with shell-safe commands."""
    src = _market_skill_md()
    src = re.sub(
        r"## Dual Execution Modes.*?## Five-Step Workflow",
        (
            "## Standalone Script Execution\n\n"
            "Every script under `scripts/` (`inspect_pdf.py`, `extract_tables_and_boxes.py`, "
            "`crop_and_verify_assets.py`, `build_html.py`, `audit_html.py`) is **self-contained** and "
            "requires no sibling imports—an agent may copy any single script to a temporary path (`$SCRIPT_DIR`) "
            "and run it directly against the user's working directory.\n\n"
            "| Stage | Standalone Script |\n"
            "| :--- | :--- |\n"
            '| 1. Inspect PDF & Text | `python3 "$SCRIPT_DIR/inspect_pdf.py" --pdf ... --out ...` |\n'
            '| 2. Styled Tables / Prompts / Refs | `python3 "$SCRIPT_DIR/extract_tables_and_boxes.py" {tables,prompts,refs} ...` |\n'
            '| 3. Crop Figures & Contact Sheets | `python3 "$SCRIPT_DIR/crop_and_verify_assets.py" {auto,manifest} ...` |\n'
            '| 4. Assemble Offline HTML | `python3 "$SCRIPT_DIR/build_html.py" --spec ... --out ...` |\n'
            '| 5. QA Validation Gate | `python3 "$SCRIPT_DIR/audit_html.py" --html ...` |\n\n'
            "## Five-Step Workflow"
        ),
        src,
        flags=re.DOTALL,
    )
    src = src.replace(
        "pip install -r ./requirements.txt\n# Or run any bundled script in an isolated environment with uv:\nuv run --with pymupdf --with pillow python3 ./scripts/inspect_pdf.py --help",
        "# Install dependencies into a local virtualenv (avoid global system installs; quote version specifiers):\n"
        'python3 -m venv .venv && .venv/bin/python -m pip install "pymupdf>=1.24.0" "pillow>=10.0.0"\n'
        "# Then invoke bundled scripts with `.venv/bin/python`, or run isolated with uv:\n"
        'uv run --with "pymupdf>=1.24.0" --with "pillow>=10.0.0" python3 "$SCRIPT_DIR/inspect_pdf.py" --help',
    )
    src = re.sub(
        r" For very dense or custom-layout papers[^\n]+\n\n",
        "\n\n",
        src,
    )
    src = src.replace("(or the matching MCP tools) ", "")
    src = src.replace(" (via file-read tools or `read_pdf_text_slice`)", " (via file-read tools)")
    src = src.replace(" (or `include_contact_sheet_images=true` on multimodal MCP hosts)", "")
    src = src.replace(
        "All helpers in `scripts/html_theme.py` (`render_document`, `build_references_html`, `prompt_card_html`) and `build_html_from_json` default to",
        "`build_html.py` defaults to",
    )
    src = src.replace("in CLI flags (`--target-lang`), JSON spec, or MCP arguments.", "via `--target-lang` or `\"target_lang\"` in `edition.json`.")
    src = src.replace("or separate Python modules (`part1_tables.py`, `part2_prompts.py`, `build_html.py`) ", "")
    src = re.sub(r"python3 \./scripts/([A-Za-z0-9_]+\.py)", r'python3 "$SCRIPT_DIR/\1"', src)
    src = src.replace("/tmp/paper_work/<slug>", '"/tmp/paper_work/$PAPER_SLUG"')
    src = src.replace("--expect-tables <N> --expect-toggles <K> --expect-refs <R>", '--expect-tables "$N" --expect-toggles "$K" --expect-refs "$R"')
    return src


def build_workbuddy_skill_md() -> str:
    """Produce WorkBuddy Open Platform compliant SKILL.md with all 8 required top-level YAML frontmatter fields."""
    src = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", src, re.DOTALL)
    if not m:
        raise ValueError("Source SKILL.md is missing YAML frontmatter")
    body = m.group(2)

    desc_en = (
        "Convert academic PDFs into self-contained, offline interactive HTML reading editions in "
        "Simplified Chinese (default) or any requested target language (en, ja, ko, fr, de, es, pt, ru, ar, etc.), "
        "featuring resumable translations, bilingual paragraphs, visually audited embedded figures, vector-styled tables, collapsible appendix prompt cards, "
        "hyperlinked references, PDF page locators, and clearly separated learner notes. Use when translating, "
        "restructuring, or creating a study edition from a selectable-text academic paper PDF. Do not use for "
        "image-only scanned PDFs requiring OCR, web pages, or plain text summaries."
    )
    desc_zh = (
        "将可选中文本的学术论文 PDF 拆解并转换为自包含、完全离线的交互式精读 HTML"
        "（默认简体中文，支持多语言、分章续译和逐段双语对照），保留矢量样式表格、"
        "视觉质检裁图、可折叠附录系统提示词卡片、可点击参考文献、原文页码定位与通俗教学注解。"
        "适用于论文精译与交互精读版制作，不适用于纯扫描无文本层 PDF 或普通网页摘要。"
    )

    frontmatter = (
        "---\n"
        f'name: "{SKILL_NAME}"\n'
        'display_name: "论文PDF精读HTML转换"\n'
        'display_name_en: "Academic Paper to Interactive HTML"\n'
        f"description: >-\n  {desc_en}\n"
        f"description_zh: >-\n  {desc_zh}\n"
        f"description_en: >-\n  {desc_en}\n"
        f'version: "{SKILL_VERSION}"\n'
        f'author: "{SKILL_AUTHOR}"\n'
        'license: "MIT"\n'
        'category: "research"\n'
        "compatibility: >-\n"
        "  Requires Python 3.10+, pymupdf>=1.24.0, and pillow>=10.0.0; optional Node.js for inline JavaScript syntax checks.\n"
        "examples_zh:\n"
        '  - "把这篇论文 PDF 转成带图注和导读注解的离线中文精读 HTML"\n'
        '  - "将这份 arXiv 多智能体基准论文重排为单栏交互式精读版并保留附录提示词卡片"\n'
        "examples_en:\n"
        '  - "Convert this arXiv PDF into a self-contained offline interactive HTML reading edition in Chinese"\n'
        '  - "Reformat this dense two-column paper PDF into an English single-column interactive study edition"\n'
        "metadata:\n"
        f"  author: {SKILL_AUTHOR}\n"
        f'  version: "{SKILL_VERSION}"\n'
        "---\n"
    )
    out = frontmatter + body
    _assert_workbuddy_frontmatter(out)
    return out


def _assert_workbuddy_frontmatter(skill_md: str) -> None:
    m = re.match(r"^---\n(.*?)\n---\n", skill_md, re.DOTALL)
    if not m:
        raise ValueError("WorkBuddy SKILL.md missing YAML frontmatter")
    fm = m.group(1)
    top_keys = set(re.findall(r"^([A-Za-z0-9_-]+):", fm, re.MULTILINE))
    missing = [k for k in WORKBUDDY_REQUIRED_TOP_KEYS if k not in top_keys]
    if missing:
        raise ValueError(f"WorkBuddy SKILL.md missing required top-level frontmatter fields: {missing}")


def build_agensi_reference(rel_path: str) -> str:
    """Trim full-repo-only references from references/*.md for the 12-file Agensi standalone bundle."""
    text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
    if rel_path == "references/build-spec.md":
        text = text.replace(" Custom Python builds can use the same helpers from `html_theme.py`.", "")
    elif rel_path == "references/pedagogy-and-translation.md":
        text = text.replace(" (handled automatically by `scripts/html_theme.py`)", " (handled automatically by `build_html.py`)")
    elif rel_path == "references/prompt-cards-and-refs.md":
        text = text.replace("via `prompt_card_html` in `scripts/html_theme.py` or ", "via ")
        text = text.replace("(done automatically by `prompt_card_html`)", "(done automatically by `build_html.py`)")
        text = text.replace("in `build_references_html`", "during HTML assembly")
    return text


def build_workbuddy_manifest() -> dict:
    return {
        "id": SKILL_NAME,
        "name": "Academic Paper to Interactive HTML",
        "display_name": "论文PDF精读HTML转换",
        "display_name_en": "Academic Paper to Interactive HTML",
        "version": SKILL_VERSION,
        "license": "MIT",
        "author": SKILL_AUTHOR,
        "entry": "SKILL.md",
        "category": "research",
        "tags": ["pdf", "academic-paper", "translation", "html", "reading-edition", "arxiv"],
        "runtime": {
            "python": ">=3.10",
            "dependencies": ["pymupdf>=1.24.0", "pillow>=10.0.0"],
            "optional_binaries": ["node"],
        },
        "description": (
            "Convert academic PDFs into self-contained, offline interactive HTML reading editions in "
            "Simplified Chinese (default) or any language, with visually verified figures, styled tables, "
            "collapsible prompt cards, hyperlinked references, and PDF page locators."
        ),
    }


def _paths_overlap(a: Path, b: Path) -> bool:
    ra, rb = a.resolve(), b.resolve()
    return ra == rb or ra in rb.parents or rb in ra.parents


def _write_text(dest: Path, content: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")


def _copy_text(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    if b"\x00" in raw:
        raise ValueError(f"Refusing to stage binary file in text-only bundle: {src}")
    raw.decode("utf-8")
    dest.write_bytes(raw)


def _expected_rel_paths(target: str) -> set[str]:
    if target == "agensi":
        return {"SKILL.md", "LICENSE.txt", "requirements.txt", *REFERENCES, *STANDALONE_SCRIPTS, "scripts/build_html.py"}
    base = {"SKILL.md", "LICENSE", "requirements.txt", *REFERENCES, *FULL_SCRIPTS, "assets/example_build_skeleton.py"}
    if target == "workbuddy":
        return base | {"manifest.json"}
    if target == "skillexchange":
        return base
    raise ValueError(f"Unknown target: {target}")


def _validate_staged_tree(staged_root: Path, target: str) -> None:
    """Validate staged tree (exact file manifest, UTF-8 text only, no symlinks, valid AST, all relative links, target invariants) before rename."""
    files = sorted(p for p in staged_root.rglob("*") if p.is_file() or p.is_symlink())
    actual_rels: set[str] = set()
    for fp in files:
        if fp.is_symlink():
            raise ValueError(f"Symlink not allowed in staged bundle: {fp}")
        actual_rels.add(fp.relative_to(staged_root).as_posix())
        raw = fp.read_bytes()
        if b"\x00" in raw:
            raise ValueError(f"Binary NUL byte found in staged file: {fp}")
        text = raw.decode("utf-8")
        if fp.suffix == ".py":
            ast.parse(text, filename=str(fp))
        elif fp.suffix == ".json":
            json.loads(text)
        elif fp.suffix == ".md":
            for raw_link in re.findall(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", text):
                if raw_link.startswith(("http://", "https://", "mailto:", "#", "paper-to-zh-html://")):
                    continue
                rel_tgt = raw_link.split("#", 1)[0].strip()
                if not rel_tgt:
                    continue
                resolved = (fp.parent / rel_tgt).resolve()
                if not resolved.exists() or not _paths_overlap(resolved, staged_root):
                    raise ValueError(f"Broken or escaping Markdown link in {fp.name}: {raw_link}")

    expected_rels = _expected_rel_paths(target)
    if actual_rels != expected_rels:
        missing = sorted(expected_rels - actual_rels)
        extra = sorted(actual_rels - expected_rels)
        raise ValueError(f"Staged file set mismatch for {target}: missing={missing}, extra={extra}")

    if target == "agensi":
        skill_txt = (staged_root / "SKILL.md").read_text(encoding="utf-8")
        for forbidden in ("mcp_server.py", "example_build_skeleton.py", "html_theme.py", "git+https://"):
            if forbidden in skill_txt:
                raise ValueError(f"Forbidden repo-only reference {forbidden!r} in Agensi SKILL.md")
    elif target == "workbuddy":
        _assert_workbuddy_frontmatter((staged_root / "SKILL.md").read_text(encoding="utf-8"))
        manifest = json.loads((staged_root / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("id") != SKILL_NAME or manifest.get("version") != SKILL_VERSION or manifest.get("entry") != "SKILL.md":
            raise ValueError(f"WorkBuddy manifest.json metadata mismatch: {manifest}")


def stage_target(target: str, stage_dir: Path) -> Path:
    resolved_stage = stage_dir.resolve()
    root = (resolved_stage / SKILL_NAME).resolve()

    if _paths_overlap(resolved_stage, REPO_ROOT) or _paths_overlap(root, REPO_ROOT):
        raise ValueError(
            f"Refusing to stage inside or overlapping source repository: stage_dir={resolved_stage}, repo={REPO_ROOT}"
        )
    if root.exists():
        raise FileExistsError(
            f"Target staging directory already exists: {root}. Pass a fresh empty --stage-dir to avoid overwriting existing files."
        )

    resolved_stage.mkdir(parents=True, exist_ok=True)
    tmp_root = Path(tempfile.mkdtemp(prefix=f".{SKILL_NAME}-{target}-", dir=str(resolved_stage)))
    try:
        if target == "agensi":
            _write_text(tmp_root / "SKILL.md", build_agensi_skill_md())
            _copy_text(REPO_ROOT / "LICENSE", tmp_root / "LICENSE.txt")
            _copy_text(REPO_ROOT / "requirements.txt", tmp_root / "requirements.txt")
            for rel in REFERENCES:
                _write_text(tmp_root / rel, build_agensi_reference(rel))
            for rel in STANDALONE_SCRIPTS:
                _copy_text(REPO_ROOT / rel, tmp_root / rel)
            _write_text(tmp_root / "scripts/build_html.py", build_standalone_build_html())
        elif target == "workbuddy":
            _write_text(tmp_root / "SKILL.md", build_workbuddy_skill_md())
            _copy_text(REPO_ROOT / "LICENSE", tmp_root / "LICENSE")
            _copy_text(REPO_ROOT / "requirements.txt", tmp_root / "requirements.txt")
            for rel in REFERENCES:
                _copy_text(REPO_ROOT / rel, tmp_root / rel)
            for rel in FULL_SCRIPTS:
                _copy_text(REPO_ROOT / rel, tmp_root / rel)
            _copy_text(REPO_ROOT / "assets/example_build_skeleton.py", tmp_root / "assets/example_build_skeleton.py")
            _write_text(
                tmp_root / "manifest.json",
                json.dumps(build_workbuddy_manifest(), ensure_ascii=False, indent=2) + "\n",
            )
        elif target == "skillexchange":
            _write_text(tmp_root / "SKILL.md", _market_skill_md())
            _copy_text(REPO_ROOT / "LICENSE", tmp_root / "LICENSE")
            _copy_text(REPO_ROOT / "requirements.txt", tmp_root / "requirements.txt")
            for rel in REFERENCES:
                _copy_text(REPO_ROOT / rel, tmp_root / rel)
            for rel in FULL_SCRIPTS:
                _copy_text(REPO_ROOT / rel, tmp_root / rel)
            _copy_text(REPO_ROOT / "assets/example_build_skeleton.py", tmp_root / "assets/example_build_skeleton.py")
        else:
            raise ValueError(f"Unknown target: {target}")

        _validate_staged_tree(tmp_root, target)
        tmp_root.rename(root)
    except Exception:
        shutil.rmtree(tmp_root, ignore_errors=True)
        raise

    return root


def zip_staged(root: Path, zip_path: Path) -> None:
    resolved_zip = zip_path.resolve()
    if _paths_overlap(resolved_zip, REPO_ROOT):
        raise ValueError(f"Refusing to write ZIP archive inside source repository: {resolved_zip}")
    if _paths_overlap(resolved_zip, root):
        raise ValueError(f"Refusing to write ZIP archive inside staged tree: {resolved_zip}")
    resolved_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(resolved_zip, "x", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in sorted(root.rglob("*")):
            if fp.is_file():
                zf.write(fp, fp.relative_to(root.parent))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", required=True, choices=("agensi", "workbuddy", "skillexchange"))
    ap.add_argument("--stage-dir", required=True, type=Path, help="Fresh output staging directory (must not overlap repo)")
    ap.add_argument("--zip", type=Path, default=None, help="Optional destination .zip archive path (must not exist or lie inside repo)")
    args = ap.parse_args()

    staged = stage_target(args.target, args.stage_dir.resolve())
    files = sorted(p.relative_to(staged) for p in staged.rglob("*") if p.is_file())
    total_bytes = sum((staged / f).stat().st_size for f in files)
    if args.zip:
        zip_staged(staged, args.zip.resolve())
    print(
        json.dumps(
            {
                "target": args.target,
                "staged_root": str(staged),
                "file_count": len(files),
                "total_bytes": total_bytes,
                "files": [str(f) for f in files],
                "zip_path": str(args.zip.resolve()) if args.zip else None,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
