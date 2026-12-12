"""Synthetic static-analysis fixture; deliberately swallows an assertion failure."""


def test_swallowed():
    actual = 1
    expected = 2
    try:
        assert actual == expected
    except AssertionError:
        pass
