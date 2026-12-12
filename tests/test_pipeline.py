from collections.abc import Sequence
from datetime import date

import pytest

from jr_jobs_tracker.errors import FetchError, StoreError
from jr_jobs_tracker.models import Job, Level, Modality
from jr_jobs_tracker.pipeline import RunSummary, run
from jr_jobs_tracker.ports import JobSource

TODAY = date(2026, 12, 12)


def job(source: str, number: int, first_seen: date = TODAY) -> Job:
    return Job(
        source=source,
        number=number,
        title="Dev Jr",
        url=f"https://github.com/{source}/issues/{number}",
        level=Level.JUNIOR,
        modality=Modality.REMOTO,
        created_at=date(2026, 12, 1),
        first_seen=first_seen,
    )


class FakeSource:
    def __init__(self, name: str, jobs: list[Job] | None = None, *, fails: bool = False) -> None:
        self.name = name
        self._jobs = jobs or []
        self._fails = fails
        self.calls = 0

    def fetch_jobs(self, today: date) -> list[Job]:
        self.calls += 1
        if self._fails:
            raise FetchError("fora do ar")
        return list(self._jobs)


class MemoryStore:
    def __init__(self, jobs: list[Job] | None = None, *, broken: bool = False) -> None:
        self.jobs = jobs or []
        self.saves = 0
        self._broken = broken

    def load(self) -> list[Job]:
        if self._broken:
            raise StoreError("cabeçalho")
        return list(self.jobs)

    def save(self, jobs: Sequence[Job]) -> None:
        self.saves += 1
        self.jobs = list(jobs)


def test_merges_every_source_and_reports_new_openings() -> None:
    old = job("a/v", 1, date(2026, 12, 1))
    store = MemoryStore([old])
    sources: list[JobSource] = [
        FakeSource("a/v", [job("a/v", 1), job("a/v", 2)]),
        FakeSource("b/v", [job("b/v", 7)]),
        FakeSource("c/v", []),
    ]
    summary = run(sources, store, TODAY)
    assert summary == RunSummary(new_by_source={"a/v": 1, "b/v": 1, "c/v": 0}, total=3)
    assert summary.new_total == 2
    assert {(j.key, j.first_seen) for j in store.jobs} == {
        ("a/v#1", date(2026, 12, 1)),
        ("a/v#2", TODAY),
        ("b/v#7", TODAY),
    }


def test_repeated_opening_in_one_run_counts_once() -> None:
    store = MemoryStore()
    summary = run([FakeSource("a/v", [job("a/v", 1), job("a/v", 1)])], store, TODAY)
    assert summary == RunSummary(new_by_source={"a/v": 1}, total=1)


def test_any_failing_source_means_nothing_is_written() -> None:
    first = FakeSource("a/v", [job("a/v", 1)])
    store = MemoryStore()
    with pytest.raises(FetchError):
        run([first, FakeSource("b/v", fails=True)], store, TODAY)
    assert first.calls == 1
    assert store.saves == 0


def test_unreadable_history_stops_before_any_request() -> None:
    source = FakeSource("a/v", [job("a/v", 1)])
    with pytest.raises(StoreError):
        run([source], MemoryStore(broken=True), TODAY)
    assert source.calls == 0
