"""Versioned history in a CSV file (one row per opening ever seen).

The file is meant to be diffed in git, so the output is deterministic: fixed columns,
UTF-8, LF, stable order (first_seen, key). Saving the same data leaves the file untouched.
"""

import csv
import io
import os
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from jr_jobs_tracker.errors import StoreError
from jr_jobs_tracker.models import Job, Level, Modality

COLUMNS = (
    "key",
    "source",
    "number",
    "level",
    "modality",
    "created_at",
    "first_seen",
    "title",
    "url",
)
# A spreadsheet treats these first characters as a formula (CSV injection).
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class CsvJobStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> list[Job]:
        if not self._path.exists():
            return []
        try:
            with self._path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle))
        except UnicodeDecodeError:
            raise StoreError(f"{self._path} não está em UTF-8") from None
        if not rows or tuple(rows[0]) != COLUMNS:
            raise StoreError(f"{self._path} tem cabeçalho inesperado; esperava {COLUMNS}")
        jobs: list[Job] = []
        seen: set[str] = set()
        for line, row in enumerate(rows[1:], start=2):
            job = _row_to_job(row, line)
            if job.key in seen:
                raise StoreError(f"linha {line}: key duplicada {job.key}")
            seen.add(job.key)
            jobs.append(job)
        return jobs

    def save(self, jobs: Sequence[Job]) -> None:
        earliest: dict[str, Job] = {}
        for job in jobs:
            kept = earliest.get(job.key)
            if kept is None or job.first_seen < kept.first_seen:
                earliest[job.key] = job
        ordered = sorted(earliest.values(), key=lambda j: (j.first_seen, j.key))
        data = _serialize(ordered)
        if self._path.exists() and self._path.read_bytes() == data:
            return
        self._write_atomically(data)

    def _write_atomically(self, data: bytes) -> None:
        tmp = self._path.with_name(self._path.name + ".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(data)
            os.replace(tmp, self._path)
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            raise StoreError(f"não foi possível gravar {self._path}: {exc.strerror}") from None


def _serialize(jobs: Sequence[Job]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for job in jobs:
        writer.writerow(
            (
                job.key,
                job.source,
                job.number,
                job.level,
                job.modality,
                job.created_at.isoformat(),
                job.first_seen.isoformat(),
                _neutralize(job.title),
                job.url,
            )
        )
    return buffer.getvalue().encode("utf-8")


def _neutralize(text: str) -> str:
    """Idempotent: an already neutralized title starts with an apostrophe."""
    return f"'{text}" if text.startswith(_FORMULA_PREFIXES) else text


def _row_to_job(row: list[str], line: int) -> Job:
    if len(row) != len(COLUMNS):
        raise StoreError(f"linha {line}: esperava {len(COLUMNS)} colunas, veio {len(row)}")
    key, source, number, level, modality, created_at, first_seen, title, url = row
    try:
        job = Job(
            source=source,
            number=int(number),
            title=title,
            url=url,
            level=Level(level),
            modality=Modality(modality),
            created_at=date.fromisoformat(created_at),
            first_seen=date.fromisoformat(first_seen),
        )
    except ValueError as exc:
        raise StoreError(f"linha {line}: valor inválido ({exc})") from None
    if job.key != key:
        raise StoreError(f"linha {line}: key {key!r} não bate com source/number")
    return job
