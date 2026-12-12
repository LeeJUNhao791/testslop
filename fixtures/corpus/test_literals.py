"""Synthetic static-analysis fixture; deliberately contains a passing literal assertion."""


def test_constant():
    assert 1 == 1
