"""Synthetic review example: the target-shaped name alone does not prove SUT identity."""

from unittest.mock import Mock


def test_mock_target():
    sut = Mock(return_value=3)
    assert sut() == 3
