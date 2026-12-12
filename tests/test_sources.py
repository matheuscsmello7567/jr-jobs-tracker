from datetime import date

import pytest

from jr_jobs_tracker.config import BOARDS, build_sources
from jr_jobs_tracker.errors import SourceChangedError
from jr_jobs_tracker.models import Job, Level, Modality
from jr_jobs_tracker.sources.github_issues import GitHubIssuesSource
from tests.conftest import load_fixture

TODAY = date(2026, 12, 12)


class FixtureFetcher:
    def __init__(self, payload: object) -> None:
        self.payload = payload
        self.urls: list[str] = []

    def fetch_all(self, url: str) -> list[object]:
        self.urls.append(url)
        assert isinstance(self.payload, list)
        return self.payload


def test_requests_open_issues_of_the_repo() -> None:
    fetcher = FixtureFetcher(load_fixture("frontendbr_vagas.json"))
    source = GitHubIssuesSource("frontendbr", "vagas", fetcher)
    source.fetch_jobs(TODAY)
    assert source.name == "frontendbr/vagas"
    assert fetcher.urls == [
        "https://api.github.com/repos/frontendbr/vagas/issues?state=open&per_page=100"
    ]


def test_keeps_only_entry_level_openings() -> None:
    source = GitHubIssuesSource(
        "backend-br", "vagas", FixtureFetcher(load_fixture("backend-br_vagas.json"))
    )
    jobs = source.fetch_jobs(TODAY)
    assert sorted(job.number for job in jobs) == [12292, 12444, 12460, 12493, 12507, 12508]
    assert {job.level for job in jobs} == {Level.JUNIOR, Level.ESTAGIO}


def test_builds_complete_jobs() -> None:
    source = GitHubIssuesSource(
        "frontendbr", "vagas", FixtureFetcher(load_fixture("frontendbr_vagas.json"))
    )
    assert source.fetch_jobs(TODAY) == [
        Job(
            source="frontendbr/vagas",
            number=8580,
            title="[Nova Lima, Brasil] Full Cycle Developer (Júnior) na Coodesh",
            url="https://github.com/frontendbr/vagas/issues/8580",
            level=Level.JUNIOR,
            modality=Modality.NAO_INFORMADO,
            created_at=date(2026, 12, 4),
            first_seen=TODAY,
        )
    ]


def test_redacts_contacts_in_titles() -> None:
    payload = [
        {
            "number": 5,
            "title": "Dev Jr - CV para pessoa@exemplo.com",
            "html_url": "https://github.com/acme/vagas/issues/5",
            "labels": [{"name": "Remoto"}],
            "created_at": "2026-12-01T00:00:00Z",
            "state": "open",
        }
    ]
    (job,) = GitHubIssuesSource("acme", "vagas", FixtureFetcher(payload)).fetch_jobs(TODAY)
    assert job.title == "Dev Jr - CV para [redigido]"
    assert job.modality == Modality.REMOTO


def test_schema_change_propagates() -> None:
    source = GitHubIssuesSource(
        "acme", "vagas", FixtureFetcher(load_fixture("schema_missing_title.json"))
    )
    with pytest.raises(SourceChangedError):
        source.fetch_jobs(TODAY)


@pytest.mark.parametrize(("owner", "repo"), [("acme/x", "vagas"), ("acme", "../v"), ("", "v")])
def test_rejects_unsafe_repository_names(owner: str, repo: str) -> None:
    with pytest.raises(ValueError, match="repositório inválido"):
        GitHubIssuesSource(owner, repo, FixtureFetcher([]))


def test_config_lists_the_three_boards() -> None:
    sources = build_sources(FixtureFetcher([]))
    assert [s.name for s in sources] == [
        "backend-br/vagas",
        "frontendbr/vagas",
        "soujava/vagas-java",
    ]
    assert len(BOARDS) == 3
