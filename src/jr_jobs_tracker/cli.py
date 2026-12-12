"""Command line entry point: ``jr-jobs-tracker [--data PATH]``.

Exit codes: 0 success, 1 scraping failure (message on stderr), 2 usage error.
GITHUB_TOKEN (optional) raises the API rate limit; it is never printed.
"""

import argparse
import os
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from jr_jobs_tracker import __version__
from jr_jobs_tracker.config import build_sources
from jr_jobs_tracker.errors import ScraperError
from jr_jobs_tracker.http.client import (
    MIN_INTERVAL_SECONDS,
    PRODUCT,
    GitHubFetcher,
    Throttle,
    build_http_client,
)
from jr_jobs_tracker.http.robots import RobotsTxtPolicy
from jr_jobs_tracker.pipeline import RunSummary, run
from jr_jobs_tracker.store.csv_store import CsvJobStore


def main(
    argv: Sequence[str] | None = None,
    *,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
    today: date | None = None,
) -> int:
    """``transport``, ``sleep`` and ``today`` exist so tests never touch the network."""
    args = _parser().parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN") or None
    try:
        with build_http_client(transport) as client:
            fetcher = GitHubFetcher(
                client,
                RobotsTxtPolicy(client, product=PRODUCT),
                token=token,
                throttle=Throttle(MIN_INTERVAL_SECONDS, sleep=sleep),
            )
            summary = run(
                build_sources(fetcher),
                CsvJobStore(args.data),
                today or datetime.now(UTC).date(),
            )
    except ScraperError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    _report(summary)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PRODUCT,
        description="Coleta vagas de entrada (júnior, estágio, trainee) de quadros da comunidade.",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("data/jobs.csv"),
        help="CSV com o histórico (padrão: data/jobs.csv)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _report(summary: RunSummary) -> None:
    for name, count in summary.new_by_source.items():
        print(f"{name}: {count} novas")
    print(f"total: {summary.total} vagas ({summary.new_total} novas nesta execução)")
