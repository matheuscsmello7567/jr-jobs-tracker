"""Contracts between layers. Concrete classes satisfy them structurally."""

from collections.abc import Sequence
from datetime import date
from typing import Protocol

from jr_jobs_tracker.models import Job


class RobotsPolicy(Protocol):
    def check(self, url: str) -> None:
        """Raise RobotsDisallowedError unless robots.txt allows fetching ``url``."""


class JsonFetcher(Protocol):
    def fetch_all(self, url: str) -> list[object]:
        """Fetch every page of a paginated JSON list and return all items."""


class JobSource(Protocol):
    @property
    def name(self) -> str:
        """Stable identifier of the source, e.g. ``owner/repo``."""

    def fetch_jobs(self, today: date) -> list[Job]:
        """Entry-level openings currently listed; ``today`` becomes ``first_seen``."""


class JobStore(Protocol):
    def load(self) -> list[Job]:
        """Every job recorded so far (empty when nothing was recorded yet)."""

    def save(self, jobs: Sequence[Job]) -> None:
        """Persist ``jobs``, keeping the earliest ``first_seen`` for a repeated key."""
