import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import httpx
import pytest

from jr_jobs_tracker.errors import FetchError, RobotsDisallowedError, SourceChangedError
from jr_jobs_tracker.http.client import (
    MAX_PAGES,
    USER_AGENT,
    GitHubFetcher,
    Throttle,
    build_http_client,
)
from tests.conftest import fixture_bytes

Handler = Callable[[httpx.Request], httpx.Response]
URL = "https://api.github.com/repos/acme/vagas/issues?state=open&per_page=100"


class RecordingRobots:
    def __init__(self, *, deny: bool = False) -> None:
        self.checked: list[str] = []
        self._deny = deny

    def check(self, url: str) -> None:
        self.checked.append(url)
        if self._deny:
            raise RobotsDisallowedError("proibido")


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@contextmanager
def fetcher_for(
    handler: Handler,
    *,
    seen: list[httpx.Request] | None = None,
    robots: RecordingRobots | None = None,
    token: str | None = None,
) -> Iterator[GitHubFetcher]:
    log = seen if seen is not None else []

    def recording(request: httpx.Request) -> httpx.Response:
        log.append(request)
        return handler(request)

    clock = FakeClock()
    with build_http_client(httpx.MockTransport(recording)) as client:
        yield GitHubFetcher(
            client,
            robots or RecordingRobots(),
            token=token,
            throttle=Throttle(0.0, clock=clock, sleep=clock.sleep),
        )


def json_page(items: str = '[{"n": 1}]', next_url: str | None = None) -> httpx.Response:
    headers = {"Content-Type": "application/json"}
    if next_url:
        headers["Link"] = f'<{next_url}>; rel="next", <{URL}&page=9>; rel="last"'
    return httpx.Response(200, content=items.encode(), headers=headers)


def test_client_has_explicit_timeouts_and_identifies_itself() -> None:
    with build_http_client() as client:
        assert client.timeout.connect == 5.0
        assert client.timeout.read == 20.0
        assert client.headers["User-Agent"] == USER_AGENT
    assert USER_AGENT.startswith("jr-jobs-tracker/0.1.0 (+https://github.com/")


def test_sends_github_headers_without_token() -> None:
    seen: list[httpx.Request] = []
    with fetcher_for(lambda _r: json_page(), seen=seen) as fetcher:
        assert fetcher.fetch_all(URL) == [{"n": 1}]
    (request,) = seen
    assert request.headers["Accept"] == "application/vnd.github+json"
    assert request.headers["X-GitHub-Api-Version"] == "2022-11-28"
    assert request.headers["User-Agent"] == USER_AGENT
    assert "Authorization" not in request.headers


def test_sends_bearer_token_but_never_shows_it() -> None:
    token = secrets.token_urlsafe(16)
    seen: list[httpx.Request] = []
    with fetcher_for(lambda _r: httpx.Response(500), seen=seen, token=token) as fetcher:
        with pytest.raises(FetchError) as info:
            fetcher.fetch_all(URL)
        assert token not in repr(fetcher)
        assert token not in str(fetcher)
    assert seen[0].headers["Authorization"] == f"Bearer {token}"
    assert token not in str(info.value)


def test_real_fixture_page_is_decoded() -> None:
    body = fixture_bytes("frontendbr_vagas.json")
    with fetcher_for(lambda _r: httpx.Response(200, content=body)) as fetcher:
        assert len(fetcher.fetch_all(URL)) == 4


def test_follows_link_next_and_checks_robots_for_every_url() -> None:
    page2 = URL + "&page=2"
    robots = RecordingRobots()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("page") == "2":
            return json_page('[{"n": 2}, {"n": 3}]')
        return json_page('[{"n": 1}]', next_url=page2)

    with fetcher_for(handler, robots=robots) as fetcher:
        assert fetcher.fetch_all(URL) == [{"n": 1}, {"n": 2}, {"n": 3}]
    assert robots.checked == [URL, page2]


def test_page_cap_raises_instead_of_truncating() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params.get("page", "1"))
        return json_page(next_url=f"{URL}&page={page + 1}")

    seen: list[httpx.Request] = []
    with (
        fetcher_for(handler, seen=seen) as fetcher,
        pytest.raises(SourceChangedError, match=f"{MAX_PAGES} páginas"),
    ):
        fetcher.fetch_all(URL)
    assert len(seen) == MAX_PAGES


def test_next_link_to_another_host_is_refused() -> None:
    seen: list[httpx.Request] = []
    handler = lambda _r: json_page(next_url="https://evil.example/steal")  # noqa: E731
    with (
        fetcher_for(handler, seen=seen, token=secrets.token_urlsafe(8)) as fetcher,
        pytest.raises(SourceChangedError, match="outro host"),
    ):
        fetcher.fetch_all(URL)
    assert [r.url.host for r in seen] == ["api.github.com"]


def test_robots_refusal_stops_before_the_request() -> None:
    seen: list[httpx.Request] = []
    with (
        fetcher_for(lambda _r: json_page(), seen=seen, robots=RecordingRobots(deny=True)) as f,
        pytest.raises(RobotsDisallowedError),
    ):
        f.fetch_all(URL)
    assert seen == []


@pytest.mark.parametrize("status", [403, 429])
def test_rate_limit_statuses_explain_themselves(status: int) -> None:
    with (
        fetcher_for(lambda _r: httpx.Response(status)) as fetcher,
        pytest.raises(FetchError, match="rate limit"),
    ):
        fetcher.fetch_all(URL)


@pytest.mark.parametrize("status", [201, 301, 404, 500, 502])
def test_any_other_non_200_status_is_a_fetch_error(status: int) -> None:
    with (
        fetcher_for(lambda _r: httpx.Response(status)) as fetcher,
        pytest.raises(FetchError, match=str(status)),
    ):
        fetcher.fetch_all(URL)


def test_network_failure_is_a_fetch_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with fetcher_for(handler) as fetcher, pytest.raises(FetchError, match="ReadTimeout"):
        fetcher.fetch_all(URL)


@pytest.mark.parametrize("body", [b"<html>oops</html>", b"\xff\xfe\x00", b""])
def test_invalid_json_means_the_source_changed(body: bytes) -> None:
    with (
        fetcher_for(lambda _r: httpx.Response(200, content=body)) as fetcher,
        pytest.raises(SourceChangedError, match="JSON"),
    ):
        fetcher.fetch_all(URL)


def test_page_that_is_not_a_list_means_the_source_changed() -> None:
    with (
        fetcher_for(lambda _r: json_page('{"message": "moved"}')) as fetcher,
        pytest.raises(SourceChangedError, match="lista"),
    ):
        fetcher.fetch_all(URL)


def test_throttle_spaces_requests() -> None:
    clock = FakeClock()
    throttle = Throttle(1.0, clock=clock, sleep=clock.sleep)
    throttle.wait()
    clock.now += 0.25
    throttle.wait()
    clock.now += 5.0
    throttle.wait()
    assert clock.sleeps == [0.75]


def test_fetcher_throttles_between_pages() -> None:
    clock = FakeClock()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("page") == "2":
            return json_page()
        return json_page(next_url=URL + "&page=2")

    with build_http_client(httpx.MockTransport(handler)) as client:
        fetcher = GitHubFetcher(
            client, RecordingRobots(), throttle=Throttle(1.0, clock=clock, sleep=clock.sleep)
        )
        fetcher.fetch_all(URL)
    assert clock.sleeps == [1.0]


def test_fetcher_has_a_default_throttle() -> None:
    with build_http_client(httpx.MockTransport(lambda _r: json_page())) as client:
        assert GitHubFetcher(client, RecordingRobots()).fetch_all(URL) == [{"n": 1}]
