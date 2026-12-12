"""Shared fixtures. No test is allowed to touch the real network."""

import json
import socket
from pathlib import Path
from typing import NoReturn

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


class RealNetworkError(RuntimeError):
    """Raised when a test tries to open a real socket connection."""


def _refuse_connect(*_args: object, **_kwargs: object) -> NoReturn:
    raise RealNetworkError("tests must not open real network connections")


@pytest.fixture(autouse=True)
def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket.socket, "connect", _refuse_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse_connect)
    monkeypatch.setattr(socket, "create_connection", _refuse_connect)


def load_fixture(name: str) -> object:
    data: object = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()
