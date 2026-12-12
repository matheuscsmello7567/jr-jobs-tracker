"""Error hierarchy. Every failure the CLI reports derives from ScraperError."""


class ScraperError(Exception):
    """Base class for every expected failure of a scraping run."""


class FetchError(ScraperError):
    """The source could not be fetched (network failure, HTTP error, rate limit)."""


class RobotsDisallowedError(ScraperError):
    """robots.txt forbids the request, or could not be read (RFC 9309: fail closed)."""


class SourceChangedError(ScraperError):
    """The source answered with something we do not recognise: the format changed."""


class StoreError(ScraperError):
    """The local history file is unreadable or not in the expected layout."""
