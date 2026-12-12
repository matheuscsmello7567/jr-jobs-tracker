"""One run: read the history, collect every source, then write once (all or nothing)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from jr_jobs_tracker.models import Job
from jr_jobs_tracker.ports import JobSource, JobStore


@dataclass(frozen=True, slots=True)
class RunSummary:
    new_by_source: dict[str, int]
    total: int

    @property
    def new_total(self) -> int:
        return sum(self.new_by_source.values())


def run(sources: Sequence[JobSource], store: JobStore, today: date) -> RunSummary:
    """Any exception from a source propagates before the store is touched."""
    existing = store.load()
    known = {job.key for job in existing}
    collected = {source.name: source.fetch_jobs(today) for source in sources}

    new_jobs: list[Job] = []
    new_by_source: dict[str, int] = {}
    for name, jobs in collected.items():
        fresh = {job.key: job for job in jobs if job.key not in known}
        new_jobs.extend(fresh.values())
        new_by_source[name] = len(fresh)

    store.save([*existing, *new_jobs])
    return RunSummary(new_by_source=new_by_source, total=len(existing) + len(new_jobs))
