"""Guard the temporary Pillow audit exception until a patched release exists.

This test fails closed if Pillow changes from the reviewed version or the explicit
exception deadline passes. At that point remove the ignore from local/CI audits and
replace this guard with a dependency audit pass.
"""
from __future__ import annotations

import importlib.metadata
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PILLOW_VERSION = "13.0.0"
EXCEPTION_DEADLINE = date(2027, 1, 31)
ADVISORY = "CVE-2026-137940"


def _locked_pillow_version() -> str:
    lockfile = (REPO_ROOT / "requirements.lock").read_text(encoding="utf-8")
    for line in lockfile.splitlines():
        if line.strip().startswith("pillow=="):
            return line.strip().split("==", 1)[1].split(";", 1)[0]
    raise AssertionError("Pillow must stay pinned in requirements.lock during exception")


def test_pillow_exception_version_and_expiry_are_explicit() -> None:
    assert importlib.metadata.version("Pillow") == PILLOW_VERSION
    assert _locked_pillow_version() == PILLOW_VERSION
    assert date.today() <= EXCEPTION_DEADLINE, (
        f"Pillow audit exception expired on {EXCEPTION_DEADLINE}; remove the ignore and "
        "resolve CVE-2026-137940 before continuing."
    )


def test_only_the_scoped_advisory_is_ignored_in_both_audits() -> None:
    local_script = (REPO_ROOT / "scripts" / "test.ps1").read_text(encoding="utf-8")
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for content, label in ((local_script, "scripts/test.ps1"), (workflow, "ci.yml")):
        assert f"--ignore-vuln {ADVISORY}" in content, label
        assert "--ignore-vuln" not in content.replace(
            f"--ignore-vuln {ADVISORY}", ""
        ), f"unexpected additional pip-audit exception in {label}"
