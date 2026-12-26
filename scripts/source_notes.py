"""Source locators and a separate, human-reviewed translation checklist."""

from __future__ import annotations

import hashlib
import html
import json
import re
from urllib.parse import urlsplit, urlunsplit

ANCHOR = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]*\Z")
REVIEW_CHECKS = (
    "caption_complete",
    "metrics_and_denominators",
    "terms_and_claim_strength",
    "editorial_notes_separate",
)


def anchor_id(value: str) -> str:
    if not isinstance(value, str) or not ANCHOR.fullmatch(value):
        raise ValueError(f"Invalid source anchor: {value!r}")
    return value


def source_note(source: dict | None, *, original_caption_label: str = "Original caption") -> str:
    """Render a 1-based PDF page locator and optionally an original caption."""
    if not source:
        return ""
    page = source.get("page")
    if type(page) is not int or page < 1:
        raise ValueError("Source page must be a positive PDF page number")
    label = html.escape(str(source.get("label") or "PDF"))
    version = source.get("version")
    if version:
        label += f" · {html.escape(str(version))}"
    end = source.get("end_page", page)
    if type(end) is not int or end < page:
        raise ValueError("Source end page must be at or after the opening page")
    locator = f"{label} · p. {page}" if end == page else f"{label} · pp. {page}–{end}"
    if url := source.get("pdf_url"):
        try:
            parts = urlsplit(str(url).strip())
        except ValueError as exc:
            raise ValueError(f"Invalid source PDF URL: {url!r}") from exc
        if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None:
            raise ValueError("Source PDF URL must be an HTTPS URL without credentials")
        url = urlunsplit(parts._replace(fragment=f"page={page}"))
        locator = (
            f'<a href="{html.escape(url, quote=True)}" target="_blank" '
            f'rel="noopener noreferrer">{locator}</a>'
        )
    original = source.get("caption_original")
    details = (
        f'<details class="source-original"><summary>{html.escape(original_caption_label)}</summary>'
        f'<p>{html.escape(original)}</p></details>'
        if original else ""
    )
    return f'<div class="source-note" data-source-page="{page}">{locator}{details}</div>'


def review_item(anchor: str, target: str, source: dict, reviewed: dict, context_html: str = "") -> dict:
    """Record review status without treating an HTML or numeric check as translation validation."""
    anchor_id(anchor)
    source_note(source)
    payload = json.dumps([source, target, context_html], sort_keys=True, ensure_ascii=False)
    revision = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    recorded = reviewed.get(anchor, {})
    if recorded and not isinstance(recorded.get("checks"), dict):
        raise ValueError(f"{anchor}: expected a review record with revision and checks")
    statuses = recorded.get("checks", {})
    stale = bool(recorded) and recorded.get("revision") != revision
    invalid = [key for key, val in statuses.items()
               if key not in REVIEW_CHECKS or val not in ("pass", "revise", "n/a")]
    if invalid:
        raise ValueError(f"{anchor}: invalid review fields or values: {invalid}")
    checks = {key: statuses.get(key, "pending") if not stale else "pending" for key in REVIEW_CHECKS}
    return {
        "anchor": anchor,
        "source": source,
        "revision": revision,
        "stale_review": stale,
        "target_caption_html": target,
        "note": recorded.get("note", "") if not stale else "",
        "checks": checks,
        "status": (
            "revise" if "revise" in checks.values()
            else "pending" if "pending" in checks.values()
            else "reviewed"
        ),
    }


def translation_flags(original: str, text: str, terms: dict[str, str], lang: str) -> list[str]:
    """Return review hints, never verdicts. Compare repeated values as well as distinct ones."""
    import unicodedata
    from collections import Counter

    def normalize(value: str) -> str:
        value = unicodedata.normalize("NFKC", value).replace("−", "-")
        value = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", value)
        return re.sub(r"\s+", " ", value).strip()

    src, dst = normalize(original), normalize(text)
    flags = []
    if src == dst:
        flags.append("unchanged")
    number = r"(?<![\dA-Za-z])[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
    for name, pattern in (
        ("numbers", number),
        ("citations", r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]"),
        ("variables", r"[Α-Ωα-ω]|(?<![a-zA-Z])(?:[A-Za-z]_[a-zA-Z0-9]+|[xyz])(?=[^A-Za-z]|$)"),
    ):
        def tokens(value: str) -> Counter:
            return Counter(re.sub(r"\s", "", token).replace("–", "-") for token in re.findall(pattern, value))
        if tokens(src) != tokens(dst):
            flags.append(name)
    for name, pattern in (("figure", r"(?:\bfig(?:ure)?\.?|图|圖)"), ("table", r"(?:\btable|表)")):
        ids = pattern + r"\s*([a-z]?\.?\d+(?:\.\d+)*[a-z]?)"
        if Counter(re.findall(ids, src.lower())) != Counter(re.findall(ids, dst.lower())):
            flags.append(name + "_refs")
    units = {"%": "%", "percent": "%", "percentage points": "pp", "个百分点": "pp",
             "pp": "pp", "ms": "ms", "毫秒": "ms", "s": "s", "seconds": "s", "秒": "s",
             "min": "min", "minutes": "min", "分钟": "min", "hours": "h", "h": "h", "小时": "h",
             "GB": "GB", "MB": "MB", "MB/s": "MB/s", "Hz": "Hz", "kHz": "kHz"}
    unit_pat = "|".join(map(re.escape, sorted(units, key=len, reverse=True)))

    def quantities(value: str) -> Counter:
        return Counter((n, units[u]) for n, u in re.findall(rf"({number})\s*({unit_pat})(?![A-Za-z])", value))

    if quantities(src) != quantities(dst):
        flags.append("units")
    if lang.lower().startswith("zh"):
        if re.search(r"\b(?:not|never|no|without|cannot)\b|n't\b", src, re.I) and not re.search(r"[不无未非否没勿缺]|並非|無", dst):
            flags.append("negation")
        if re.search(r"\b(?:may|might|can|could|suggests?|up to)\b", src, re.I) and not re.search(r"[可能或]|表明|提示|至多|最高|最多|有望", dst):
            flags.append("claim_strength")
    for term, preferred in terms.items():
        if (re.search(r"(?<![a-zA-Z0-9])" + re.escape(term) + r"(?![a-zA-Z0-9])", src, re.I)
                and preferred.casefold() not in dst.casefold()):
            flags.append("term:" + term)
    return flags
