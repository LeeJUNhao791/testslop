"""Synthetic valid custom-helper contract; the exception target rebinds self."""
from unittest import TestCase


class CallbackError(Exception):
    def assertTrue(self, value):
        self.value = value


class TestCallback(TestCase):
    def test_value(self):
        try:
            raise CallbackError()
        except CallbackError as self:
            self.assertTrue(True)
            assert self.value
