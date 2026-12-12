"""robots.txt compliance (RFC 9309), one fetch per host, through the shared HTTP client.

- 2xx: parse and obey the rules for our product token.
- 4xx: "unavailable" -> everything is allowed (api.github.com answers 404 today).
- 5xx, unresolved redirects or network errors: "unreachable" -> everything is disallowed.

The matcher is our own because ``urllib.robotparser`` is not RFC 9309: it ignores the
``*`` and ``$`` special characters and applies the first matching rule instead of the
longest one, so it would let us fetch paths that robots.txt forbids.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

import httpx

from jr_jobs_tracker.errors import RobotsDisallowedError

# RFC 9309 section 2.5: parse at least 500 KiB; anything after it is ignored.
MAX_ROBOTS_BYTES = 500 * 1024
_SAFE = "!$&'()*+,/:;=?@~"


@dataclass(frozen=True, slots=True)
class _Rule:
    allow: bool
    length: int
    pattern: re.Pattern[str]


class RobotsRules:
    """The rules of one robots.txt that apply to ``product``."""

    def __init__(self, lines: Iterable[str], product: str) -> None:
        groups: list[tuple[set[str], list[_Rule]]] = []
        in_agents = False
        for raw in lines:
            key, _, value = raw.split("#", 1)[0].partition(":")
            key, value = key.strip().casefold(), value.strip()
            if key == "user-agent":
                if not in_agents:
                    groups.append((set(), []))
                groups[-1][0].add(value.casefold())
                in_agents = True
            elif key in {"allow", "disallow"} and groups:
                in_agents = False
                if value:
                    groups[-1][1].append(_compile(key == "allow", value))
        token = product.casefold()
        ours = [rules for agents, rules in groups if token in agents]
        if not ours:
            ours = [rules for agents, rules in groups if "*" in agents]
        self._rules = [rule for rules in ours for rule in rules]

    def allows(self, path: str) -> bool:
        """Longest match wins; on a tie Allow wins; no match means allowed."""
        target = _normalize(path)
        best: _Rule | None = None
        for rule in self._rules:
            if rule.pattern.match(target) and (
                best is None or (rule.length, rule.allow) > (best.length, best.allow)
            ):
                best = rule
        return best is None or best.allow


def _normalize(text: str) -> str:
    return quote(unquote(text), safe=_SAFE)


def _compile(allow: bool, value: str) -> _Rule:
    path = _normalize(value)
    anchored = path.endswith("$")
    body = path.removesuffix("$") if anchored else path
    regex = ".*".join(re.escape(part) for part in body.split("*"))
    return _Rule(allow, len(path), re.compile(regex + ("$" if anchored else "")))


class RobotsTxtPolicy:
    def __init__(self, client: httpx.Client, *, product: str) -> None:
        self._client = client
        self._product = product
        self._by_origin: dict[str, RobotsRules] = {}

    def check(self, url: str) -> None:
        """Raise RobotsDisallowedError unless robots.txt lets us fetch ``url``."""
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        rules = self._by_origin.get(origin)
        if rules is None:
            rules = self._fetch(origin)
            self._by_origin[origin] = rules
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        if not rules.allows(path):
            raise RobotsDisallowedError(f"robots.txt de {origin} proíbe {parts.path}")

    def _fetch(self, origin: str) -> RobotsRules:
        robots_url = f"{origin}/robots.txt"
        try:
            with self._client.stream("GET", robots_url, follow_redirects=True) as response:
                body = _read_capped(response) if response.is_success else b""
        except httpx.HTTPError as exc:
            raise RobotsDisallowedError(
                f"não foi possível ler {robots_url} ({type(exc).__name__}); "
                "bloqueando por segurança"
            ) from None
        if response.is_success:
            return RobotsRules(body.decode("utf-8", errors="replace").splitlines(), self._product)
        if response.is_client_error:
            return RobotsRules([], self._product)  # 4xx: no rules, everything allowed
        raise RobotsDisallowedError(
            f"{robots_url} respondeu {response.status_code}; bloqueando por segurança"
        )


def _read_capped(response: httpx.Response) -> bytes:
    """Stop downloading at MAX_ROBOTS_BYTES instead of buffering a huge file."""
    received = bytearray()
    for chunk in response.iter_bytes():
        received += chunk
        if len(received) >= MAX_ROBOTS_BYTES:
            break
    return bytes(received[:MAX_ROBOTS_BYTES])
