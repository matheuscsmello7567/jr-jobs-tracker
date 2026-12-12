import dataclasses
from datetime import date

import pytest

import jr_jobs_tracker
from jr_jobs_tracker.errors import (
    FetchError,
    RobotsDisallowedError,
    ScraperError,
    SourceChangedError,
    StoreError,
)
from jr_jobs_tracker.models import Job, Level, Modality


def make_job(**overrides: object) -> Job:
    fields: dict[str, object] = {
        "source": "acme/vagas",
        "number": 7,
        "title": "Dev Júnior",
        "url": "https://github.com/acme/vagas/issues/7",
        "level": Level.JUNIOR,
        "modality": Modality.REMOTO,
        "created_at": date(2026, 12, 1),
        "first_seen": date(2026, 12, 2),
    }
    fields.update(overrides)
    return Job(**fields)  # type: ignore[arg-type]


def test_key_combines_source_and_number() -> None:
    assert make_job().key == "acme/vagas#7"


def test_job_is_immutable() -> None:
    job = make_job()
    with pytest.raises(dataclasses.FrozenInstanceError):
        job.title = "outro"  # type: ignore[misc]


def test_enums_serialize_as_plain_strings() -> None:
    assert [str(level) for level in Level] == ["junior", "estagio", "trainee"]
    assert [str(m) for m in Modality] == ["remoto", "hibrido", "presencial", "nao_informado"]


@pytest.mark.parametrize(
    "error", [FetchError, RobotsDisallowedError, SourceChangedError, StoreError]
)
def test_every_error_is_a_scraper_error(error: type[Exception]) -> None:
    assert issubclass(error, ScraperError)


def test_package_exposes_installed_version() -> None:
    assert jr_jobs_tracker.__version__ == "0.1.0"
