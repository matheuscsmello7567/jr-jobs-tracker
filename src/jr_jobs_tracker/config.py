"""The job boards this tracker follows."""

from jr_jobs_tracker.ports import JobSource, JsonFetcher
from jr_jobs_tracker.sources.github_issues import GitHubIssuesSource

BOARDS: tuple[tuple[str, str], ...] = (
    ("backend-br", "vagas"),
    ("frontendbr", "vagas"),
    ("soujava", "vagas-java"),
)


def build_sources(fetcher: JsonFetcher) -> list[JobSource]:
    return [GitHubIssuesSource(owner, repo, fetcher) for owner, repo in BOARDS]
