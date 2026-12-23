"""Tests for the CVE gate: block on fixable findings, warn on the rest."""

from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from dnd_tools.cve_gate import AuditError, gate, parse_report, run_audit

LOCAL = {"name": "dnd-tools", "skip_reason": "not found on PyPI"}


def dep(name: str, *vulns: tuple[str, list[str]]) -> dict[str, Any]:
    return {
        "name": name,
        "version": "1.0",
        "vulns": [{"id": i, "fix_versions": fixes, "aliases": []} for i, fixes in vulns],
    }


def report(*deps: dict[str, Any]) -> str:
    return json.dumps({"dependencies": list(deps), "fixes": []})


def test_clean_scan_passes_silently() -> None:
    assert gate(lambda: report(LOCAL, dep("click"))) == (0, "")


def test_unfixable_cve_passes_but_is_reported() -> None:
    code, message = gate(lambda: report(dep("pillow", ("CVE-1", []))))
    assert code == 0
    assert "CVE-1" in message
    assert "not blocking" in message


def test_fixable_cve_blocks_and_names_the_fix() -> None:
    code, message = gate(lambda: report(dep("pillow", ("CVE-1", ["1.1"]))))
    assert code == 1
    assert "fixed in 1.1" in message


def test_one_fixable_among_unfixable_blocks_and_lists_both() -> None:
    code, message = gate(lambda: report(dep("pillow", ("CVE-1", []), ("CVE-2", ["2.0"]))))
    assert code == 1
    assert "CVE-1" in message
    assert "CVE-2" in message


def test_unaudited_dependency_is_reported() -> None:
    skipped = {"name": "mystery", "skip_reason": "no metadata"}
    code, message = gate(lambda: report(dep("click"), skipped))
    assert code == 0
    assert "mystery: no metadata" in message


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json",
        "[]",
        "{}",
        '{"dependencies": []}',
        '{"dependencies": [{"name": "click"}]}',
        '{"dependencies": [{"name": "a", "version": "1", "vulns": [{"id": "CVE-1"}]}]}',
    ],
)
def test_unreadable_report_fails_closed(text: str) -> None:
    with pytest.raises(AuditError):
        parse_report(text)
    assert gate(lambda: text)[0] == 1


@pytest.mark.parametrize(("code", "stdout"), [(2, "{}"), (1, ""), (0, "  ")])
def test_crashed_audit_fails_closed(
    monkeypatch: pytest.MonkeyPatch, code: int, stdout: str
) -> None:
    def fake(*_: object, **__: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess([], code, stdout, "boom")

    monkeypatch.setattr(subprocess, "run", fake)
    with pytest.raises(AuditError):
        run_audit()
    assert gate()[0] == 1


def test_missing_pip_audit_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(*_: object, **__: object) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("pip-audit")

    monkeypatch.setattr(subprocess, "run", fake)
    assert gate()[0] == 1
