import runpy
import secrets
import sys
from datetime import date
from pathlib import Path

import httpx
import pytest

from jr_jobs_tracker.cli import main
from tests.conftest import fixture_bytes

TODAY = date(2026, 12, 12)
FIXTURE_BY_REPO = {
    "/repos/backend-br/vagas/issues": "backend-br_vagas.json",
    "/repos/frontendbr/vagas/issues": "frontendbr_vagas.json",
    "/repos/soujava/vagas-java/issues": "soujava_vagas-java.json",
}


class FakeGitHub:
    def __init__(self, *, failing_path: str | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []
        self._failing_path = failing_path

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == self._failing_path:
            return httpx.Response(502)
        return httpx.Response(200, content=fixture_bytes(FIXTURE_BY_REPO[request.url.path]))

    def run(self, *argv: str) -> int:
        return main(
            list(argv), transport=httpx.MockTransport(self), sleep=self.sleeps.append, today=TODAY
        )


@pytest.fixture(autouse=True)
def _no_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)


def test_collects_all_boards_into_the_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data" / "jobs.csv"
    github = FakeGitHub()
    assert github.run("--data", str(data)) == 0
    lines = data.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 + 8
    assert all(",2026-12-12," in line for line in lines[1:])
    out = capsys.readouterr().out
    assert "backend-br/vagas: 6 novas" in out
    assert "soujava/vagas-java: 1 novas" in out
    assert "total: 8 vagas (8 novas nesta execução)" in out
    assert "Authorization" not in github.requests[-1].headers
    assert github.requests[0].url.path == "/robots.txt"
    assert len(github.sleeps) == 2


def test_second_run_adds_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = tmp_path / "jobs.csv"
    FakeGitHub().run("--data", str(data))
    before = data.read_bytes()
    assert FakeGitHub().run("--data", str(data)) == 0
    assert data.read_bytes() == before
    assert "total: 8 vagas (0 novas nesta execução)" in capsys.readouterr().out


def test_uses_github_token_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    token = secrets.token_urlsafe(16)
    monkeypatch.setenv("GITHUB_TOKEN", token)
    github = FakeGitHub()
    assert github.run("--data", str(tmp_path / "jobs.csv")) == 0
    api_requests = [r for r in github.requests if r.url.path != "/robots.txt"]
    assert {r.headers["Authorization"] for r in api_requests} == {f"Bearer {token}"}
    assert all("Authorization" not in r.headers for r in github.requests if r not in api_requests)
    captured = capsys.readouterr()
    assert token not in captured.out + captured.err


def test_failure_exits_1_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "jobs.csv"
    github = FakeGitHub(failing_path="/repos/soujava/vagas-java/issues")
    assert github.run("--data", str(data)) == 1
    assert not data.exists()
    captured = capsys.readouterr()
    assert captured.err.startswith("erro: ")
    assert "502" in captured.err
    assert captured.out == ""


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--version"])
    assert info.value.code == 0
    assert capsys.readouterr().out.strip() == "jr-jobs-tracker 0.1.0"


def test_usage_error_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--nope"])
    assert info.value.code == 2
    assert "usage" in capsys.readouterr().err


def test_python_dash_m_entry_point(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["jr_jobs_tracker", "--version"])
    with pytest.raises(SystemExit) as info:
        runpy.run_module("jr_jobs_tracker", run_name="__main__", alter_sys=True)
    assert info.value.code == 0
    assert "0.1.0" in capsys.readouterr().out
