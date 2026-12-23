import copy
from datetime import date

import pytest

from jr_jobs_tracker.errors import SourceChangedError
from jr_jobs_tracker.parsing.github_issues import Issue, parse_issues
from tests.conftest import load_fixture

VALID: dict[str, object] = {
    "number": 42,
    "title": "[Remoto] Dev Júnior",
    "html_url": "https://github.com/acme/vagas/issues/42",
    "labels": [{"name": "Júnior"}, {"name": "Remoto"}],
    "created_at": "2026-12-09T18:59:29Z",
    "state": "open",
}


def with_changes(**changes: object) -> list[object]:
    item = copy.deepcopy(VALID)
    item.update(changes)
    return [item]


def without(field: str) -> list[object]:
    item = copy.deepcopy(VALID)
    del item[field]
    return [item]


def test_parses_a_valid_issue() -> None:
    assert parse_issues([VALID]) == [
        Issue(
            number=42,
            title="[Remoto] Dev Júnior",
            url="https://github.com/acme/vagas/issues/42",
            labels=("Júnior", "Remoto"),
            created_at=date(2026, 12, 9),
        )
    ]


@pytest.mark.parametrize(
    ("fixture", "expected_count"),
    [
        ("backend-br_vagas.json", 9),
        ("frontendbr_vagas.json", 4),
        ("soujava_vagas-java.json", 3),
    ],
)
def test_parses_real_fixtures(fixture: str, expected_count: int) -> None:
    assert len(parse_issues(load_fixture(fixture))) == expected_count


def test_drops_pull_requests() -> None:
    issues = parse_issues(load_fixture("soujava_vagas-java.json"))
    assert not any(issue.title.startswith("chore(deps)") for issue in issues)


def test_empty_response_means_the_source_changed() -> None:
    with pytest.raises(SourceChangedError, match="nenhuma issue"):
        parse_issues(load_fixture("empty.json"))


def test_board_with_only_pull_requests_has_no_opening() -> None:
    # 2026-12-23: soujava/vagas-java had 14 open items, all pull requests, and the
    # error it raised stopped the two boards that did have openings.
    assert parse_issues(load_fixture("only_pull_requests.json")) == []


@pytest.mark.parametrize(
    ("fixture", "field"),
    [("schema_missing_title.json", "title"), ("schema_labels_as_strings.json", "labels")],
)
def test_broken_schema_fixtures_are_rejected(fixture: str, field: str) -> None:
    with pytest.raises(SourceChangedError, match=field):
        parse_issues(load_fixture(fixture))


@pytest.mark.parametrize("payload", [{"message": "Not Found"}, "texto", None])
def test_payload_must_be_a_list(payload: object) -> None:
    with pytest.raises(SourceChangedError, match="lista"):
        parse_issues(payload)


def test_item_must_be_an_object() -> None:
    with pytest.raises(SourceChangedError, match="objeto"):
        parse_issues([[1, 2]])


@pytest.mark.parametrize("field", ["number", "title", "html_url", "labels", "created_at", "state"])
def test_missing_field_is_rejected(field: str) -> None:
    with pytest.raises(SourceChangedError, match=field):
        parse_issues(without(field))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("number", "42"),
        ("number", True),
        ("number", 0),
        ("title", 42),
        ("html_url", None),
        ("html_url", "javascript:alert(1)"),
        ("html_url", "https://evil.example/acme/vagas/issues/42"),
        ("labels", "Júnior"),
        ("labels", [{"nome": "Júnior"}]),
        ("labels", [{"name": 1}]),
        ("labels", ["Júnior"]),
        ("created_at", 1733770769),
        ("created_at", "ontem"),
        ("state", 1),
        ("state", "closed"),
    ],
)
def test_wrong_type_or_value_is_rejected(field: str, value: object) -> None:
    with pytest.raises(SourceChangedError, match=field):
        parse_issues(with_changes(**{field: value}))
