"""CLI for the same JSON builder used by the MCP server."""

from __future__ import annotations

import argparse
import json

try:
    from .mcp_server import _tool_build_html_from_json
except ImportError:
    from mcp_server import _tool_build_html_from_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, dest="spec_path")
    parser.add_argument("--out", required=True, dest="out_html")
    parser.add_argument("--target-lang")
    parser.add_argument("--review-out", help="Save a separate translation review checklist as JSON")
    parser.add_argument("--optimize-images", action="store_true", default=None)
    args = parser.parse_args()
    report = _tool_build_html_from_json(vars(args))
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(0 if report["audit"]["result"] == "PASS" else 1)


if __name__ == "__main__":
    main()
