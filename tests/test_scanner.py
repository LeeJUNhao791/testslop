import textwrap
import unittest

from testslop.scanner import scan_source


def scan(body, prefix="", changed_lines=None):
    source = prefix + "def test_example():\n" + textwrap.indent(textwrap.dedent(body).strip() + "\n", "    ")
    return scan_source(source.encode(), "tests/test_example.py", changed_lines)


def ids(report):
    return [(finding["rule_id"], finding["severity"]) for finding in report["findings"]]


class ScannerTests(unittest.TestCase):
    def test_literal_truth_has_evidence_and_repair(self):
        report = scan("assert 1 == 1")
        self.assertEqual(ids(report), [("TS001", "blocking")])
        finding = report["findings"][0]
        self.assertEqual((finding["path"], finding["line"]), ("tests/test_example.py", 2))
        self.assertEqual(finding["evidence"], "assert 1 == 1")
        self.assertIn("literal", finding["rationale"])
        self.assertIn("actual", finding["repair_hint"])

    def test_literal_forms_and_false_assertions(self):
        for expression in ("True", "'ok'", "[1]", "not False", "2 < 3", "'x' in ('x', 'y')"):
            with self.subTest(expression=expression):
                self.assertEqual(ids(scan("assert " + expression)), [("TS001", "blocking")])
        for expression in ("False", "0", "1 == 2", "result == result", "result is not None", "value or True"):
            with self.subTest(expression=expression):
                self.assertEqual(ids(scan("assert " + expression)), [])

    def test_unittest_alias_and_null_contract(self):
        source = """from unittest import TestCase as Case
class TestValue(Case):
    def test_value(self):
        self.assertEqual(3, 3)
        self.assertTrue(True)
        self.assertFalse(False)
        self.assertIsNotNone(actual)
        self.assertIsNone(optional)
"""
        report = scan_source(source.encode(), "test_case.py")
        self.assertEqual(ids(report), [("TS001", "blocking")] * 3)
        self.assertEqual(report["test_functions"], 1)

    def test_custom_assert_helpers_and_shadowed_unittest_are_not_builtins(self):
        source = """from unittest import TestCase
TestCase = CustomCase
class TestValue(TestCase):
    def test_value(self):
        self.assertEqual(1, 1)
        assert_custom(True)
"""
        self.assertEqual(ids(scan_source(source.encode(), "test_case.py")), [])
        source = """import unittest as u
class TestValue(u.TestCase):
    def assertTrue(self, value):
        record(value)
    def test_value(self):
        self.assertTrue(True)
"""
        self.assertEqual(ids(scan_source(source.encode(), "test_case.py")), [])

    def test_swallowed_assertion_is_blocking(self):
        for handler in ("AssertionError", "Exception", "BaseException", "(ValueError, AssertionError)", ""):
            suffix = " " + handler if handler else ""
            body = "try:\n    assert actual == expected\nexcept" + suffix + ":\n    pass"
            with self.subTest(handler=handler):
                self.assertEqual(ids(scan(body)), [("TS002", "blocking")])

    def test_empty_ellipsis_and_docstring_handlers(self):
        for handler_body in ("...", "'ignored'\npass"):
            body = "try:\n    assert actual\nexcept AssertionError:\n" + textwrap.indent(handler_body, "    ")
            self.assertEqual(ids(scan(body)), [("TS002", "blocking")])

    def test_expected_exceptions_reraise_and_fail_remain_valid(self):
        bodies = (
            "try:\n    operation()\nexcept ValueError:\n    pass\nelse:\n    assert False",
            "try:\n    assert actual\nexcept ValueError:\n    pass",
            "try:\n    assert actual\nexcept AssertionError:\n    raise",
            "try:\n    assert actual\nexcept AssertionError:\n    pytest.fail('failed')",
            "try:\n    assert actual\nexcept AssertionError:\n    raise\nexcept Exception:\n    pass",
            "with pytest.raises(ValueError):\n    operation()",
            "if platform.system() == 'Windows':\n    pytest.skip('unix only')\nassert actual == expected",
        )
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(ids(scan(body, "import pytest\n")), [])

    def test_builtin_exception_aliases_and_shadowing(self):
        body = "try:\n    assert actual\nexcept AE:\n    pass"
        self.assertEqual(ids(scan(body, "from builtins import AssertionError as AE\n")), [("TS002", "blocking")])
        body = "AssertionError = CustomError\ntry:\n    assert actual\nexcept AssertionError:\n    pass"
        self.assertEqual(ids(scan(body)), [])
        source = "def test_value(AssertionError):\n    try:\n        assert actual\n    except AssertionError:\n        pass\n"
        self.assertEqual(ids(scan_source(source.encode(), "test_value.py")), [])

    def test_mock_sut_is_hint_only_and_boundary_mocks_are_valid(self):
        body = "sut = Fake(return_value=3)\nassert sut() == 3"
        self.assertEqual(ids(scan(body, "from unittest.mock import MagicMock as Fake\n")), [("TS003", "review")])
        body = "network = Fake(return_value=b'ok')\nassert service(network) == b'ok'"
        self.assertEqual(ids(scan(body, "from unittest.mock import Mock as Fake\n")), [])
        body = "sut = Fake()\nsut = RealService()\nassert sut() == 3"
        self.assertEqual(ids(scan(body, "from unittest.mock import Mock as Fake\n")), [])
        body = "Fake = OtherFactory\nsut = Fake()\nassert sut() == 3"
        self.assertEqual(ids(scan(body, "from unittest.mock import Mock as Fake\n")), [])

    def test_nested_helpers_and_expected_exception_context_are_out_of_scope(self):
        body = "def helper():\n    assert True\nwith pytest.raises(AssertionError):\n    assert True\nhelper()"
        report = scan(body, "import pytest\n")
        self.assertEqual(ids(report), [])
        self.assertEqual(report["test_functions"], 1)

    def test_changed_lines_filter_findings_without_hiding_parse_errors(self):
        source = b"def test_value():\n    assert True\n    assert 1 == 1\n"
        report = scan_source(source, "test_value.py", {3})
        self.assertEqual([finding["line"] for finding in report["findings"]], [3])
        broken = scan_source(b"def test_value(:", "test_value.py", set())
        self.assertEqual(broken["status"], "error")
        self.assertEqual(broken["errors"][0]["code"], "parse_error")

    def test_input_is_never_executed_and_source_hash_is_stable(self):
        import hashlib
        source = b"raise RuntimeError('must not execute')\ndef test_value():\n    assert True\n"
        report = scan_source(source, "test_value.py")
        self.assertEqual(ids(report), [("TS001", "blocking")])
        self.assertEqual(report["sha256"], hashlib.sha256(source).hexdigest())
        self.assertEqual(report["bytes"], len(source))

    def test_unsupported_empty_scope_and_bad_encoding_are_reported(self):
        for source, code in ((b"value = 1", "no_supported_tests"), (b"\xff", "decode_error")):
            with self.subTest(code=code):
                report = scan_source(source, "test_value.py")
                self.assertEqual(report["status"], "error")
                self.assertEqual(report["errors"][0]["code"], code)

    def test_explicit_overrides_static_methods_and_mixin_identity_are_not_assumed(self):
        sources = (
            "from unittest import TestCase\nclass TestValue(TestCase):\n    assertTrue = custom_helper\n    def test_value(self):\n        self.assertTrue(True)\n",
            "from unittest import TestCase\nclass TestValue(TestCase):\n    @staticmethod\n    def test_value(self):\n        self.assertTrue(True)\n",
            "from unittest import TestCase\nclass TestValue(CustomAssertions, TestCase):\n    def test_value(self):\n        self.assertTrue(True)\n",
            "from unittest import TestCase\nTestCase.assertTrue = custom_helper\nclass TestValue(TestCase):\n    def test_value(self):\n        self.assertTrue(True)\n",
        )
        for source in sources:
            with self.subTest(source=source):
                self.assertEqual(ids(scan_source(source.encode(), "test_value.py")), [])

    def test_else_contract_encoding_and_assert_raises_aliases(self):
        body = "try:\n    assert actual\nexcept AssertionError:\n    pass\nelse:\n    pytest.fail('expected assertion')"
        self.assertEqual(ids(scan(body, "import pytest\n")), [])
        body = "with expected(AssertionError):\n    assert True"
        self.assertEqual(ids(scan(body, "from pytest import raises as expected\n")), [])
        source = "import unittest as u\nclass TestValue(u.TestCase):\n    def test_value(self):\n        with self.assertRaises(AssertionError):\n            assert True\n"
        self.assertEqual(ids(scan_source(source.encode(), "test_value.py")), [])
        encoded = b"# coding: latin-1\ndef test_value():\n    result = '\xe9'\n    assert result == expected\n"
        self.assertEqual(scan_source(encoded, "test_value.py")["status"], "checked")

    def test_excessive_source_is_unable_before_ast_processing(self):
        source = b"#" * (1024 * 1024 + 1)
        report = scan_source(source, "test_value.py")
        self.assertEqual((report["status"], report["errors"][0]["code"]), ("error", "source_too_large"))

    def test_loop_rebinding_does_not_claim_a_single_mock_binding(self):
        body = "sut = Mock()\nfor sut in real_targets:\n    assert sut() == 3"
        self.assertEqual(ids(scan(body, "from unittest.mock import Mock\n")), [])


if __name__ == "__main__":
    unittest.main()
