"""Block a commit on dependency CVEs that have a fix; warn about the rest.

``pip-audit`` exits non-zero for every known vulnerability, including one with
no patched release yet. Blocking on those stops all work in the repo over a
problem nobody here can act on. This reads pip-audit's JSON report and splits
the findings:

- **A fixed version exists** — block. The answer is to upgrade.
- **No fixed version exists** — pass, and print the finding on every commit, so
  it never looks like a clean scan. It starts blocking by itself once the
  advisory lists a fix.

It fails closed: if pip-audit crashes or its report cannot be read, the commit
is blocked, because a scan that never ran must not look like one that passed.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass

LOCAL_PACKAGE = "dnd-tools"
AUDIT_COMMAND = ("pip-audit", "--progress-spinner", "off", "--format", "json")


class AuditError(Exception):
    """pip-audit did not produce a report that can be trusted."""


@dataclass(frozen=True)
class Finding:
    package: str
    version: str
    vuln_id: str
    fix_versions: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    findings: tuple[Finding, ...]
    unaudited: tuple[str, ...]

    @property
    def fixable(self) -> list[Finding]:
        return [f for f in self.findings if f.fix_versions]

    @property
    def unfixable(self) -> list[Finding]:
        return [f for f in self.findings if not f.fix_versions]


def parse_report(text: str) -> Report:
    """Parse ``pip-audit --format json`` output, rejecting anything malformed."""
    findings: list[Finding] = []
    unaudited: list[str] = []
    try:
        dependencies = json.loads(text)["dependencies"]
        if not dependencies:
            raise AuditError("pip-audit reported no dependencies at all")
        for dep in dependencies:
            if "skip_reason" in dep:
                if dep["name"] != LOCAL_PACKAGE:
                    unaudited.append(f"{dep['name']}: {dep['skip_reason']}")
                continue
            findings.extend(
                Finding(dep["name"], dep["version"], vuln["id"], tuple(vuln["fix_versions"]))
                for vuln in dep["vulns"]
            )
    except (ValueError, KeyError, TypeError) as exc:
        raise AuditError(f"unreadable pip-audit report: {exc!r}") from exc
    return Report(tuple(findings), tuple(unaudited))


def run_audit() -> str:
    """Run pip-audit and return its JSON. Exit code 1 only means "found some"."""
    try:
        result = subprocess.run(AUDIT_COMMAND, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise AuditError(f"could not run pip-audit: {exc}") from exc
    if result.returncode not in (0, 1) or not result.stdout.strip():
        raise AuditError(f"pip-audit exited {result.returncode}:\n{result.stderr.strip()}")
    return result.stdout


def gate(audit: Callable[[], str] = run_audit) -> tuple[int, str]:
    """Return the exit code and the message to print (empty when clean)."""
    try:
        report = parse_report(audit())
    except AuditError as exc:
        return 1, f"=== pre-commit: CVE scan FAILED TO RUN ===\n{exc}"

    lines: list[str] = []
    if report.fixable:
        lines.append("=== pre-commit: CVEs with a fix available — commit BLOCKED ===")
        lines += [
            f"{f.package} {f.version}  {f.vuln_id}  fixed in {', '.join(f.fix_versions)}"
            for f in report.fixable
        ]
        lines.append("Upgrade with: uv --directory scripts lock --upgrade-package <name>")
    if report.unfixable:
        lines.append("=== pre-commit: CVEs with no fix yet (not blocking) ===")
        lines += [f"{f.package} {f.version}  {f.vuln_id}" for f in report.unfixable]
    if report.unaudited:
        lines.append("=== pre-commit: dependencies pip-audit could not scan ===")
        lines += report.unaudited
    return (1 if report.fixable else 0), "\n".join(lines)


def main() -> None:
    code, message = gate()
    if message:
        print(f"\n{message}", file=sys.stderr)
    sys.exit(code)


if __name__ == "__main__":
    main()
