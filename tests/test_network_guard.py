import socket

import pytest

from tests.conftest import RealNetworkError


def test_real_socket_connection_is_refused() -> None:
    with socket.socket() as sock, pytest.raises(RealNetworkError):
        sock.connect(("127.0.0.1", 9))


def test_create_connection_is_refused() -> None:
    with pytest.raises(RealNetworkError):
        socket.create_connection(("example.com", 443))
