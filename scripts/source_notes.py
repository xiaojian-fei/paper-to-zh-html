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
    locator = f"{label} · p. {page}"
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
