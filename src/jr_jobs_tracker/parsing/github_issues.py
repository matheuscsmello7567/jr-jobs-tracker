"""GitHub "list repository issues" JSON -> validated issues.

This is the only module that knows the shape of the API response. Anything unexpected
(missing field, wrong type, empty response) raises SourceChangedError instead of guessing.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

from jr_jobs_tracker.errors import SourceChangedError

_ISSUE_URL_PREFIX = "https://github.com/"


@dataclass(frozen=True, slots=True)
class Issue:
    number: int
    title: str
    url: str
    labels: tuple[str, ...]
    created_at: date


def parse_issues(payload: object) -> list[Issue]:
    """Validate every item, drop pull requests, and refuse an empty response.

    An empty response means something changed upstream. A board whose open items are all
    pull requests is valid: it just has no opening today, and must not stop the others.
    """
    if not isinstance(payload, list):
        raise SourceChangedError(f"esperava uma lista de issues, veio {type(payload).__name__}")
    if not payload:
        raise SourceChangedError("a fonte devolveu nenhuma issue aberta")
    return [_parse_item(item) for item in payload if not _is_pull_request(item)]


def _is_pull_request(item: object) -> bool:
    return isinstance(item, Mapping) and "pull_request" in item


def _parse_item(item: object) -> Issue:
    if not isinstance(item, Mapping):
        raise SourceChangedError(f"esperava um objeto por issue, veio {type(item).__name__}")
    number = _field(item, "number", int)
    if isinstance(number, bool) or number <= 0:
        raise SourceChangedError(f"campo 'number' inválido: {number!r}")
    url = _field(item, "html_url", str)
    if not url.startswith(_ISSUE_URL_PREFIX):
        raise SourceChangedError(f"campo 'html_url' fora de {_ISSUE_URL_PREFIX}")
    state = _field(item, "state", str)
    if state != "open":
        raise SourceChangedError(f"campo 'state' inesperado: {state!r}")
    return Issue(
        number=number,
        title=_field(item, "title", str),
        url=url,
        labels=_labels(_field(item, "labels", list)),
        created_at=_date(_field(item, "created_at", str)),
    )


def _field[T](item: Mapping[object, object], name: str, kind: type[T]) -> T:
    if name not in item:
        raise SourceChangedError(f"campo '{name}' ausente")
    value = item[name]
    if not isinstance(value, kind):
        raise SourceChangedError(
            f"campo '{name}' deveria ser {kind.__name__}, veio {type(value).__name__}"
        )
    return value


def _labels(raw: list[object]) -> tuple[str, ...]:
    names: list[str] = []
    for label in raw:
        if not isinstance(label, Mapping) or not isinstance(label.get("name"), str):
            raise SourceChangedError("campo 'labels' deveria ser lista de {name: str}")
        names.append(label["name"])
    return tuple(names)


def _date(raw: str) -> date:
    try:
        return datetime.fromisoformat(raw).date()
    except ValueError:
        raise SourceChangedError(f"campo 'created_at' não é data ISO: {raw!r}") from None
