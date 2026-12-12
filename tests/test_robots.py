from collections.abc import Callable, Iterator
from contextlib import contextmanager

import httpx
import pytest

from jr_jobs_tracker.errors import RobotsDisallowedError
from jr_jobs_tracker.http.robots import RobotsTxtPolicy

Handler = Callable[[httpx.Request], httpx.Response]
API_URL = "https://api.github.com/repos/acme/vagas/issues"


@pytest.fixture
def requests() -> list[httpx.Request]:
    return []


@contextmanager
def policy_for(handler: Handler, seen: list[httpx.Request]) -> Iterator[RobotsTxtPolicy]:
    def recording(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    with httpx.Client(transport=httpx.MockTransport(recording)) as client:
        yield RobotsTxtPolicy(client, product="jr-jobs-tracker")


def test_404_allows_everything_and_is_cached(requests: list[httpx.Request]) -> None:
    with policy_for(lambda _r: httpx.Response(404), requests) as policy:
        policy.check(API_URL)
        policy.check(API_URL + "?page=2")
    assert [str(r.url) for r in requests] == ["https://api.github.com/robots.txt"]


def test_each_host_has_its_own_robots(requests: list[httpx.Request]) -> None:
    with policy_for(lambda _r: httpx.Response(404), requests) as policy:
        policy.check(API_URL)
        policy.check("https://other.example/x")
    assert [r.url.host for r in requests] == ["api.github.com", "other.example"]


def test_disallow_for_our_agent_blocks(requests: list[httpx.Request]) -> None:
    body = "User-agent: jr-jobs-tracker\nDisallow: /repos/\n"
    with (
        policy_for(lambda _r: httpx.Response(200, text=body), requests) as policy,
        pytest.raises(RobotsDisallowedError, match="proíbe"),
    ):
        policy.check(API_URL)


def test_rules_for_other_paths_still_allow(requests: list[httpx.Request]) -> None:
    body = "User-agent: *\nDisallow: /private/\n"
    with policy_for(lambda _r: httpx.Response(200, text=body), requests) as policy:
        policy.check(API_URL)
        with pytest.raises(RobotsDisallowedError):
            policy.check("https://api.github.com/private/x")


def test_redirect_is_followed(requests: list[httpx.Request]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(301, headers={"Location": "https://api.github.com/r.txt"})
        return httpx.Response(200, text="User-agent: *\nDisallow: /\n")

    with policy_for(handler, requests) as policy, pytest.raises(RobotsDisallowedError):
        policy.check(API_URL)
    assert len(requests) == 2


@pytest.mark.parametrize("status", [500, 503, 302])
def test_server_error_or_unresolved_status_blocks_everything(
    status: int, requests: list[httpx.Request]
) -> None:
    with (
        policy_for(lambda _r: httpx.Response(status), requests) as policy,
        pytest.raises(RobotsDisallowedError, match=str(status)),
    ):
        policy.check(API_URL)


def test_network_error_blocks_everything(requests: list[httpx.Request]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with (
        policy_for(handler, requests) as policy,
        pytest.raises(RobotsDisallowedError, match="ConnectError"),
    ):
        policy.check(API_URL)


def _check(body: str | bytes, url: str = API_URL) -> None:
    content = body.encode() if isinstance(body, str) else body
    with policy_for(lambda _r: httpx.Response(200, content=content), []) as policy:
        policy.check(url)


# RFC 9309 section 2.2.2: "*" and "$" are special; the longest match wins, Allow on a tie.
@pytest.mark.parametrize(
    ("body", "url"),
    [
        ("User-agent: *\nDisallow: /repos/*/issues\n", API_URL),
        ("User-agent: *\nAllow: /\nDisallow: /repos/\n", API_URL),
        ("User-agent: *\nDisallow: /*?state=\n", API_URL + "?state=open"),
        ("User-agent: *\nDisallow: /*.json$\n", "https://api.github.com/x.json"),
        ("User-agent: *\nDisallow: /repos/%61cme/\n", API_URL),
        ("User-agent: other\nUser-agent: JR-Jobs-Tracker\nDisallow: /repos\n", API_URL),
        (
            "User-agent: jr-jobs-tracker\nAllow: /x\n\nUser-agent: jr-jobs-tracker\nDisallow: /\n",
            API_URL,
        ),
    ],
)
def test_rfc9309_disallow(body: str, url: str) -> None:
    with pytest.raises(RobotsDisallowedError):
        _check(body, url)


@pytest.mark.parametrize(
    ("body", "url"),
    [
        ("User-agent: *\nDisallow: /repos/\nAllow: /repos/acme/\n", API_URL),
        ("User-agent: *\nDisallow: /repos/acme\nAllow: /repos/acme\n", API_URL),
        ("User-agent: *\nDisallow: /*.json$\n", API_URL + "?x=a.json&y=1"),
        ("User-agent: *\nDisallow: /\n\nUser-agent: jr-jobs-tracker\nAllow: /\n", API_URL),
        ("User-agent: *\nDisallow:\n# comment\nCrawl-delay: 5\nnonsense\n", API_URL),
        ("Disallow: /\nUser-agent: other\nDisallow: /\n", API_URL),
        ("User-agent: jr-jobs-tracker-pro\nDisallow: /\n", API_URL),
    ],
)
def test_rfc9309_allow(body: str, url: str) -> None:
    _check(body, url)


def test_only_the_first_500_kib_are_parsed() -> None:
    _check(b"User-agent: *\n" + b"#" * 600 * 1024 + b"\nDisallow: /\n")
