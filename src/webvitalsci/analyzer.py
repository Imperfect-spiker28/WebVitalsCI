"""Static bundle budget and HTML performance analyzer."""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional

DEFAULT_BUDGET: Dict[str, float] = {
    "max_js_kb": 250.0,
    "max_css_kb": 75.0,
    "max_total_kb": 1500.0,
    "max_asset_kb": 500.0,
}

_EXT_CATEGORY = {
    ".js": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".css": "css",
    ".html": "html",
    ".htm": "html",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".avif": "image",
    ".svg": "image",
    ".gif": "image",
    ".woff": "font",
    ".woff2": "font",
    ".ttf": "font",
    ".otf": "font",
}


@dataclass
class AssetMetric:
    path: str
    category: str
    raw_bytes: int
    gzip_bytes: int


@dataclass
class VitalsFinding:
    rule_id: str
    severity: str  # HIGH | MEDIUM | LOW
    target: str
    message: str


@dataclass
class AuditReport:
    root_dir: str
    assets: List[AssetMetric] = field(default_factory=list)
    category_bytes: Dict[str, int] = field(default_factory=dict)
    category_gzip_bytes: Dict[str, int] = field(default_factory=dict)
    total_bytes: int = 0
    total_gzip_bytes: int = 0
    findings: List[VitalsFinding] = field(default_factory=list)
    budget_passed: bool = True


class _HtmlPerfParser(HTMLParser):
    def __init__(self, rel_path: str) -> None:
        super().__init__()
        self.rel_path = rel_path
        self.findings: List[VitalsFinding] = []
        self._in_head = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "head":
            self._in_head = True
        elif t == "body":
            self._in_head = False

        if t == "script" and "src" in attr_map:
            is_module = attr_map.get("type", "").lower() == "module"
            has_async_or_defer = "async" in attr_map or "defer" in attr_map
            if self._in_head and not (is_module or has_async_or_defer):
                self.findings.append(
                    VitalsFinding(
                        rule_id="WV101",
                        severity="MEDIUM",
                        target=self.rel_path,
                        message=f"Render-blocking <script src='{attr_map['src']}'> in <head> lacks defer/async/module.",
                    )
                )

        if t == "img":
            if "width" not in attr_map or "height" not in attr_map:
                src = attr_map.get("src", "<unknown>")
                self.findings.append(
                    VitalsFinding(
                        rule_id="WV102",
                        severity="LOW",
                        target=self.rel_path,
                        message=f"<img src='{src}'> is missing explicit width/height attributes (CLS risk).",
                    )
                )

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "head":
            self._in_head = False


def load_budget(budget_path: Optional[str | Path]) -> Dict[str, float]:
    merged = dict(DEFAULT_BUDGET)
    if budget_path:
        data = json.loads(Path(budget_path).read_text(encoding="utf-8"))
        for key in merged:
            if key in data:
                merged[key] = float(data[key])
    return merged


def audit_directory(dist_dir: str | Path, budget_path: Optional[str | Path] = None) -> AuditReport:
    root = Path(dist_dir).resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Directory not found: {root}")

    budget = load_budget(budget_path)
    report = AuditReport(root_dir=str(root))

    for file_path in sorted(root.rglob("*")):
        if not file_path.is_file():
            continue
        rel = file_path.relative_to(root).as_posix()
        raw = file_path.read_bytes()
        gz = gzip.compress(raw, compresslevel=6)
        ext = file_path.suffix.lower()
        cat = _EXT_CATEGORY.get(ext, "other")

        metric = AssetMetric(path=rel, category=cat, raw_bytes=len(raw), gzip_bytes=len(gz))
        report.assets.append(metric)
        report.category_bytes[cat] = report.category_bytes.get(cat, 0) + len(raw)
        report.category_gzip_bytes[cat] = report.category_gzip_bytes.get(cat, 0) + len(gz)
        report.total_bytes += len(raw)
        report.total_gzip_bytes += len(gz)

        if len(raw) / 1024.0 > budget["max_asset_kb"]:
            report.findings.append(
                VitalsFinding(
                    rule_id="WV004",
                    severity="MEDIUM",
                    target=rel,
                    message=f"Asset exceeds max_asset_kb ({len(raw)/1024.0:.1f} KB > {budget['max_asset_kb']:.1f} KB).",
                )
            )
            report.budget_passed = False

        if cat == "html":
            parser = _HtmlPerfParser(rel)
            parser.feed(raw.decode("utf-8", errors="replace"))
            report.findings.extend(parser.findings)

    js_kb = report.category_bytes.get("js", 0) / 1024.0
    css_kb = report.category_bytes.get("css", 0) / 1024.0
    total_kb = report.total_bytes / 1024.0

    if js_kb > budget["max_js_kb"]:
        report.findings.append(
            VitalsFinding(
                rule_id="WV001",
                severity="HIGH",
                target="bundle/js",
                message=f"Total JS weight {js_kb:.1f} KB exceeds budget {budget['max_js_kb']:.1f} KB.",
            )
        )
        report.budget_passed = False

    if css_kb > budget["max_css_kb"]:
        report.findings.append(
            VitalsFinding(
                rule_id="WV002",
                severity="HIGH",
                target="bundle/css",
                message=f"Total CSS weight {css_kb:.1f} KB exceeds budget {budget['max_css_kb']:.1f} KB.",
            )
        )
        report.budget_passed = False

    if total_kb > budget["max_total_kb"]:
        report.findings.append(
            VitalsFinding(
                rule_id="WV003",
                severity="HIGH",
                target="bundle/total",
                message=f"Total build weight {total_kb:.1f} KB exceeds budget {budget['max_total_kb']:.1f} KB.",
            )
        )
        report.budget_passed = False

    return report
