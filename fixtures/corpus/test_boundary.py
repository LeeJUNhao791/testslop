"""Synthetic valid example: mock an I/O dependency and run the real target."""

from unittest.mock import Mock


def fetch_text(network):
    return network.get().decode("utf-8")


def test_io_boundary():
    network = Mock()
    network.get.return_value = b"ok"
    assert fetch_text(network) == "ok"
