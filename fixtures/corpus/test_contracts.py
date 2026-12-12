"""Synthetic valid null and expected-exception contracts."""

import unittest


class TestContracts(unittest.TestCase):
    def test_null_contract(self):
        record = {"kind": "created"}
        self.assertIsNotNone(record)
        self.assertEqual(record["kind"], "created")

    def test_exception_contract(self):
        with self.assertRaises(ValueError):
            int("not-an-integer")
