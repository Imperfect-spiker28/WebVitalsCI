"""Tests for WebVitalsCI."""

from __future__ import annotations

import json
from pathlib import Path

from webvitalsci.analyzer import audit_directory
from webvitalsci.cli import main


def test_clean_site_passes_budget(tmp_path: Path) -> None:
    site = tmp_path / "dist"
    site.mkdir()
    (site / "index.html").write_text(
        '<!doctype html><html><head><script type="module" src="/a.js"></script></head>'
        '<body><img src="/p.png" width="100" height="100" alt="x"></body></html>',
        encoding="utf-8",
    )
    (site / "a.js").write_text("console.log(1);", encoding="utf-8")

    report = audit_directory(site)
    assert report.budget_passed is True
    assert report.findings == []


def test_detects_budget_exceeded_and_html_hazards(tmp_path: Path) -> None:
    site = tmp_path / "dist"
    site.mkdir()
    (site / "index.html").write_text(
        '<html><head><script src="/blocking.js"></script></head>'
        '<body><img src="/hero.jpg"></body></html>',
        encoding="utf-8",
    )
    (site / "blocking.js").write_text("x" * 2048, encoding="utf-8")

    budget = tmp_path / "budget.json"
    budget.write_text('{"max_js_kb": 1.0}', encoding="utf-8")

    report = audit_directory(site, budget_path=budget)
    assert report.budget_passed is False
    ids = {f.rule_id for f in report.findings}
    assert {"WV001", "WV101", "WV102"}.issubset(ids)


def test_cli_fail_on_budget_and_json_output(tmp_path: Path, capsys) -> None:
    site = tmp_path / "dist"
    site.mkdir()
    (site / "main.css").write_text("body{color:#fff;}" * 200, encoding="utf-8")
    budget = tmp_path / "budget.json"
    budget.write_text('{"max_css_kb": 1.0}', encoding="utf-8")

    rc = main(["audit", str(site), "--budget", str(budget), "--fail-on-budget", "--json"])
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["budget_passed"] is False
    assert any(f["rule_id"] == "WV002" for f in payload["findings"])
