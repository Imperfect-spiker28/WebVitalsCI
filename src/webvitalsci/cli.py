"""Command-line interface for WebVitalsCI."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from .analyzer import AuditReport, audit_directory


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="webvitalsci",
        description="Static bundle budget and HTML performance regression checker for CI/CD.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Audit a built frontend directory")
    p_audit.add_argument("dist_dir", help="Path to built output directory (e.g. dist/)")
    p_audit.add_argument("--budget", default=None, help="Optional JSON budget file")
    p_audit.add_argument("--fail-on-budget", action="store_true", help="Exit 1 when budget rules fail")
    p_audit.add_argument("--json", action="store_true", help="Emit JSON report")
    p_audit.add_argument("--markdown", action="store_true", help="Emit Markdown summary table")

    return parser


def _render_markdown(report: AuditReport) -> str:
    lines = [
        "### WebVitalsCI Build Audit",
        "",
        f"- **Assets scanned:** {len(report.assets)}",
        f"- **Total raw weight:** {report.total_bytes / 1024.0:.1f} KB ({report.total_gzip_bytes / 1024.0:.1f} KB gzip)",
        f"- **Budget status:** {'PASSED' if report.budget_passed else 'FAILED'}",
        "",
    ]
    if report.findings:
        lines.append("| Severity | Rule | Target | Message |")
        lines.append("| :--- | :--- | :--- | :--- |")
        for f in report.findings:
            lines.append(f"| `{f.severity}` | `{f.rule_id}` | `{f.target}` | {f.message} |")
    else:
        lines.append("All asset budgets and HTML performance checks passed.")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "audit":
        try:
            report = audit_directory(args.dist_dir, budget_path=args.budget)
        except (FileNotFoundError, json.JSONDecodeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        if args.json:
            payload = {
                "root_dir": report.root_dir,
                "assets_count": len(report.assets),
                "total_kb": round(report.total_bytes / 1024.0, 2),
                "total_gzip_kb": round(report.total_gzip_bytes / 1024.0, 2),
                "category_kb": {k: round(v / 1024.0, 2) for k, v in report.category_bytes.items()},
                "budget_passed": report.budget_passed,
                "findings": [
                    {
                        "rule_id": f.rule_id,
                        "severity": f.severity,
                        "target": f.target,
                        "message": f.message,
                    }
                    for f in report.findings
                ],
            }
            print(json.dumps(payload, indent=2))
        elif args.markdown:
            print(_render_markdown(report))
        else:
            print(
                f"Audited {len(report.assets)} asset(s): "
                f"{report.total_bytes / 1024.0:.1f} KB raw / {report.total_gzip_bytes / 1024.0:.1f} KB gzip"
            )
            for f in report.findings:
                print(f"[{f.severity}] {f.rule_id} {f.target} - {f.message}")

        if args.fail_on_budget and not report.budget_passed:
            return 1
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
