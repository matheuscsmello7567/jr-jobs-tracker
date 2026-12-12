"""A community job board kept as GitHub issues (one issue per opening)."""

import re
from datetime import date

from jr_jobs_tracker.classify import classify_level, classify_modality, redact
from jr_jobs_tracker.models import Job
from jr_jobs_tracker.parsing.github_issues import parse_issues
from jr_jobs_tracker.ports import JsonFetcher

_NAME = re.compile(r"[A-Za-z0-9_.-]+")


class GitHubIssuesSource:
    def __init__(self, owner: str, repo: str, fetcher: JsonFetcher) -> None:
        for part in (owner, repo):
            if not _NAME.fullmatch(part) or part.startswith("."):
                raise ValueError(f"nome de repositório inválido: {owner}/{repo}")
        self._name = f"{owner}/{repo}"
        self._fetcher = fetcher

    @property
    def name(self) -> str:
        return self._name

    def fetch_jobs(self, today: date) -> list[Job]:
        url = f"https://api.github.com/repos/{self._name}/issues?state=open&per_page=100"
        jobs: list[Job] = []
        for issue in parse_issues(self._fetcher.fetch_all(url)):
            level = classify_level(issue.labels, issue.title)
            if level is None:
                continue
            jobs.append(
                Job(
                    source=self._name,
                    number=issue.number,
                    title=redact(issue.title),
                    url=issue.url,
                    level=level,
                    modality=classify_modality(issue.labels, issue.title),
                    created_at=issue.created_at,
                    first_seen=today,
                )
            )
        return jobs
