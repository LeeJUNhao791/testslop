"""Synthetic pytest source, parsed without requiring pytest to be installed."""

import sys
import pytest


def test_exception_contract():
    with pytest.raises(ValueError):
        int("not-an-integer")


def test_platform_contract():
    if sys.platform == "win32":
        pytest.skip("synthetic POSIX-only contract")
    assert sys.platform != "win32"
