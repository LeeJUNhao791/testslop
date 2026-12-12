"""Synthetic defective default unittest case; retain TS001 and TS002 detection."""
from unittest import TestCase as Case


class TestDefault(Case):
    def test_value(case):
        case.assertTrue(True)
        actual, expected = 1, 2
        try:
            case.assertEqual(actual, expected)
        except AssertionError:
            pass
