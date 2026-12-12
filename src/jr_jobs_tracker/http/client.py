"""Polite, paginated GitHub REST client.

Every request: robots.txt check, minimum spacing, explicit timeouts, identifying
User-Agent. The token, when given, is sent only to the API origin and never appears in
repr, logs or error messages.
"""

import time
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx

from jr_jobs_tracker import __version__
from jr_jobs_tracker.errors import FetchError, SourceChangedError
from jr_jobs_tracker.ports import RobotsPolicy

PRODUCT = "jr-jobs-tracker"
USER_AGENT = f"{PRODUCT}/{__version__} (+https://github.com/matheuscsmello7567/jr-jobs-tracker)"
TIMEOUT = httpx.Timeout(connect=5.0, read=20.0, write=10.0, pool=5.0)
MIN_INTERVAL_SECONDS = 1.0
# 10 pages x 100 issues. The boards hold a few hundred open issues; more means a change.
MAX_PAGES = 10
_API_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
_RATE_LIMIT_STATUSES = frozenset({403, 429})


def build_http_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    """The one HTTP client of a run. Tests inject an ``httpx.MockTransport``."""
    return httpx.Client(transport=transport, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})


class Throttle:
    """Guarantees at least ``min_interval`` seconds between consecutive ``wait`` calls."""

    def __init__(
        self,
        min_interval: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self) -> None:
        if self._last is not None:
            remaining = self._min_interval - (self._clock() - self._last)
            if remaining > 0:
                self._sleep(remaining)
        self._last = self._clock()


class GitHubFetcher:
    def __init__(
        self,
        client: httpx.Client,
        robots: RobotsPolicy,
        *,
        token: str | None = None,
        throttle: Throttle | None = None,
    ) -> None:
        self._client = client
        self._robots = robots
        self._headers = dict(_API_HEADERS)
        if token:
            self._headers["Authorization"] = f"Bearer {token}"
        self._throttle = throttle or Throttle(MIN_INTERVAL_SECONDS)

    def __repr__(self) -> str:
        return f"GitHubFetcher(authenticated={'Authorization' in self._headers})"

    def fetch_all(self, url: str) -> list[object]:
        """Follow ``Link: rel="next"`` up to MAX_PAGES; never silently truncate."""
        origin = _origin(url)
        items: list[object] = []
        page_url = url
        for _ in range(MAX_PAGES):
            response = self._get(page_url)
            items.extend(_decode_page(response, page_url))
            next_url = response.links.get("next", {}).get("url")
            if next_url is None:
                return items
            if _origin(next_url) != origin:
                raise SourceChangedError(f"paginação de {url} aponta para outro host")
            page_url = next_url
        raise SourceChangedError(f"{url} passou de {MAX_PAGES} páginas; recusando truncar")

    def _get(self, url: str) -> httpx.Response:
        self._robots.check(url)
        self._throttle.wait()
        try:
            response = self._client.get(url, headers=self._headers)
        except httpx.HTTPError as exc:
            raise FetchError(f"falha de rede em {url}: {type(exc).__name__}") from None
        if response.status_code in _RATE_LIMIT_STATUSES:
            raise FetchError(
                f"{url} respondeu {response.status_code}: provável rate limit da API do "
                "GitHub; tente mais tarde ou defina GITHUB_TOKEN"
            )
        if response.status_code != httpx.codes.OK:
            raise FetchError(f"{url} respondeu {response.status_code}")
        return response


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _decode_page(response: httpx.Response, url: str) -> list[object]:
    try:
        page: object = response.json()
    except ValueError:
        raise SourceChangedError(f"{url} não devolveu JSON válido") from None
    if not isinstance(page, list):
        raise SourceChangedError(f"{url} deveria devolver uma lista JSON")
    return page
