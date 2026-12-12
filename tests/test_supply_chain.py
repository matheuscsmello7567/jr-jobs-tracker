"""Guards the pins that keep CI and the scheduled scrape reproducible and tamper-resistant."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
SHA = re.compile(r"[0-9a-f]{40}")


def _locked_version(package: str) -> str:
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    found = re.search(rf'^name = "{package}"\nversion = "([^"]+)"', lock, re.MULTILINE)
    assert found is not None
    return found.group(1)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_actions_are_pinned_to_a_commit_sha(workflow: Path) -> None:
    refs = re.findall(r"uses: *\S+@(\S+)", workflow.read_text(encoding="utf-8"))
    assert refs
    assert all(SHA.fullmatch(ref) for ref in refs)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
def test_setup_uv_installs_a_fixed_uv_version(workflow: Path) -> None:
    """Without ``version`` setup-uv downloads whatever uv is latest on the day."""
    text = workflow.read_text(encoding="utf-8")
    steps = re.findall(r"uses: astral-sh/setup-uv@\S+.*\n((?: {8,}.*\n)*)", text)
    assert steps
    assert all(re.search(r'version: "\d+\.\d+\.\d+"', step) for step in steps)


def test_pre_commit_hooks_are_frozen_to_a_commit_sha() -> None:
    """Tags are mutable: ``rev`` must be a SHA, as ``pre-commit autoupdate --freeze`` writes."""
    config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    revs = re.findall(r"rev: *(\S+)", config)
    assert revs
    assert all(SHA.fullmatch(rev) for rev in revs)


def test_pre_commit_ruff_matches_the_locked_ruff() -> None:
    config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert f"# frozen: v{_locked_version('ruff')}" in config
