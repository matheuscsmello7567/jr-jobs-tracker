import os
from datetime import date
from pathlib import Path

import pytest

from jr_jobs_tracker.errors import StoreError
from jr_jobs_tracker.models import Job, Level, Modality
from jr_jobs_tracker.store.csv_store import COLUMNS, CsvJobStore

HEADER = "key,source,number,level,modality,created_at,first_seen,title,url\n"


def job(number: int, first_seen: date = date(2026, 12, 2), title: str = "Dev Júnior") -> Job:
    return Job(
        source="acme/vagas",
        number=number,
        title=title,
        url=f"https://github.com/acme/vagas/issues/{number}",
        level=Level.JUNIOR,
        modality=Modality.HIBRIDO,
        created_at=date(2026, 12, 1),
        first_seen=first_seen,
    )


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "data" / "jobs.csv"


def test_missing_file_loads_as_empty(path: Path) -> None:
    assert CsvJobStore(path).load() == []


def test_writes_fixed_columns_utf8_lf_sorted(path: Path) -> None:
    CsvJobStore(path).save([job(9, date(2026, 12, 3)), job(10), job(2)])
    assert tuple(HEADER.strip().split(",")) == COLUMNS
    assert (
        path.read_bytes()
        == (
            HEADER + "acme/vagas#10,acme/vagas,10,junior,hibrido,2026-12-01,2026-12-02,Dev Júnior,"
            "https://github.com/acme/vagas/issues/10\n"
            "acme/vagas#2,acme/vagas,2,junior,hibrido,2026-12-01,2026-12-02,Dev Júnior,"
            "https://github.com/acme/vagas/issues/2\n"
            "acme/vagas#9,acme/vagas,9,junior,hibrido,2026-12-01,2026-12-03,Dev Júnior,"
            "https://github.com/acme/vagas/issues/9\n"
        ).encode()
    )


def test_round_trip_with_quotes_and_commas(path: Path) -> None:
    jobs = [job(1, title='Dev "Jr", remoto')]
    store = CsvJobStore(path)
    store.save(jobs)
    assert store.load() == jobs


def test_empty_history_still_writes_the_header(path: Path) -> None:
    CsvJobStore(path).save([])
    assert path.read_text(encoding="utf-8") == HEADER


def test_duplicate_key_keeps_the_earliest_first_seen(path: Path) -> None:
    store = CsvJobStore(path)
    store.save([job(1, date(2026, 12, 5), "novo"), job(1, date(2026, 12, 2), "velho")])
    assert [(j.first_seen, j.title) for j in store.load()] == [(date(2026, 12, 2), "velho")]


def test_same_first_seen_keeps_the_first_occurrence(path: Path) -> None:
    store = CsvJobStore(path)
    store.save([job(1, title="existente"), job(1, title="recém-coletado")])
    assert [j.title for j in store.load()] == ["existente"]


def test_saving_without_changes_does_not_touch_the_file(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = CsvJobStore(path)
    store.save([job(1), job(2)])
    before = path.read_bytes()

    def forbidden(*_args: object) -> None:
        raise AssertionError("file rewritten without changes")

    monkeypatch.setattr(os, "replace", forbidden)
    store.save(store.load())
    assert path.read_bytes() == before


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "\t", "\r"])
def test_neutralizes_csv_injection(path: Path, prefix: str) -> None:
    store = CsvJobStore(path)
    store.save([job(1, title=f"{prefix}HYPERLINK(1)")])
    (loaded,) = store.load()
    assert loaded.title == f"'{prefix}HYPERLINK(1)"
    before = path.read_bytes()
    store.save([loaded])
    assert path.read_bytes() == before


def test_failed_write_keeps_the_old_file_and_no_temp(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = CsvJobStore(path)
    store.save([job(1)])
    before = path.read_bytes()

    def broken_replace(*_args: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "replace", broken_replace)
    with pytest.raises(StoreError, match="não foi possível gravar"):
        store.save([job(1), job(2)])
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == ["jobs.csv"]


@pytest.mark.parametrize(
    "content",
    [
        "",
        "titulo,url\n",
        HEADER.replace("title,url", "url,title"),
    ],
)
def test_wrong_header_fails_loudly(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="utf-8")
    with pytest.raises(StoreError, match="cabeçalho"):
        CsvJobStore(path).load()


GOOD_ROW = (
    "acme/vagas#1,acme/vagas,1,junior,remoto,2026-12-01,2026-12-02,Dev,"
    "https://github.com/acme/vagas/issues/1\n"
)


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        ("acme/vagas#1,acme/vagas,1\n", "colunas"),
        (GOOD_ROW.replace(",1,junior", ",um,junior"), "linha 2"),
        (GOOD_ROW.replace("junior", "pleno"), "linha 2"),
        (GOOD_ROW.replace("remoto", "lua"), "linha 2"),
        (GOOD_ROW.replace("2026-12-02", "ontem"), "linha 2"),
        (GOOD_ROW.replace("acme/vagas#1", "acme/vagas#2"), "key"),
        (GOOD_ROW + GOOD_ROW, "duplicada"),
    ],
)
def test_corrupted_rows_fail_loudly(path: Path, row: str, reason: str) -> None:
    path.parent.mkdir(parents=True)
    path.write_text(HEADER + row, encoding="utf-8")
    with pytest.raises(StoreError, match=reason):
        CsvJobStore(path).load()


def test_non_utf8_file_fails_loudly(path: Path) -> None:
    path.parent.mkdir(parents=True)
    path.write_bytes(HEADER.encode() + "título".encode("latin-1"))
    with pytest.raises(StoreError, match="UTF-8"):
        CsvJobStore(path).load()
