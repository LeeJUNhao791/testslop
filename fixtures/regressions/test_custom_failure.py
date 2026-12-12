"""Synthetic valid exception contract; failureException is explicitly ValueError."""
from unittest import TestCase


class TestCustom(TestCase):
    failureException = ValueError

    def test_value(self):
        caught = False
        try:
            self.assertEqual(1, 2)
        except ValueError:
            caught = True
        except AssertionError:
            pass
        assert caught
