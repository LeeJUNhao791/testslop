import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self):
        scratch = PROJECT / ".testslop-tmp"
        scratch.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = dict(os.environ, PYTHONPATH=str(PROJECT / "src"), PYTHONDONTWRITEBYTECODE="1",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_OPTIONAL_LOCKS="0",
                        GIT_CEILING_DIRECTORIES=str(scratch))

    def write(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))
        return target

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "testslop", *args], cwd=self.root, env=self.env,
                              capture_output=True, text=True, encoding="utf-8", timeout=20)

    def report(self, *args):
        result = self.run_cli("check", *args, "--json")
        self.assertEqual(result.stderr, "")
        report = json.loads(result.stdout)
        self.assertEqual(report["exit_code"], result.returncode)
        self.assertNotIn("Traceback", result.stdout)
        return result.returncode, report

    def git(self, *args):
        result = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "user.name=Synthetic Fixture",
                                 "-c", "user.email=fixture@example.invalid", *args], cwd=self.root,
                                env=self.env, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", "replace"))
        return result.stdout.decode("utf-8", "surrogateescape").strip()

    def init_git(self):
        self.git("init", "-b", "main")

    def commit(self, message):
        self.git("add", "--all")
        self.git("commit", "-m", message)

    def test_version_flag(self):
        result = self.run_cli("--version")
        self.assertEqual((result.returncode, result.stdout.strip(), result.stderr), (0, "testslop 0.1.0", ""))

    def test_explicit_clean_and_blocking_outputs_match_input_hashes(self):
        target = self.write("test_space [x].py", "raise RuntimeError('never execute')\ndef test_value():\n    assert actual == 2\n")
        before = hashlib.sha256(target.read_bytes()).hexdigest()
        code, report = self.report(target.name)
        self.assertEqual((code, report["status"], report["coverage"]), (0, "ok", "complete_for_supported_scope"))
        self.assertEqual(report["files"][0]["sha256"], before)
        self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), before)
        self.write(target.name, "def test_value():\n    assert True\n")
        code, report = self.report(target.name)
        self.assertEqual((code, report["summary"]["blocking"]), (1, 1))
        markdown = self.run_cli("check", target.name)
        self.assertEqual(markdown.returncode, code)
        self.assertIn("TS001", markdown.stdout)
        self.assertIn("blocking=1", markdown.stdout)

    def test_mock_hint_does_not_block(self):
        self.write("test_hint.py", "from unittest.mock import Mock\ndef test_value():\n    sut = Mock(return_value=3)\n    assert sut() == 3\n")
        code, report = self.report("test_hint.py")
        self.assertEqual((code, report["summary"]["blocking"], report["summary"]["review"]), (0, 0, 1))
        self.assertEqual(report["findings"][0]["rule_id"], "TS003")

    def test_parse_and_unsupported_errors_take_precedence(self):
        self.write("test_block.py", "def test_value():\n    assert True\n")
        self.write("test_broken.py", "def test_value(:")
        self.write("test_widget.js", "throw Error('never execute')")
        code, report = self.report(".")
        self.assertEqual((code, report["coverage"], report["summary"]["blocking"]), (2, "partial", 1))
        self.assertEqual([item["path"] for item in report["files"]], ["test_block.py", "test_broken.py", "test_widget.js"])
        self.assertEqual([error["code"] for item in report["files"] for error in item["errors"]], ["parse_error", "unsupported_language"])

    def test_invalid_arguments_and_missing_inputs_are_unable_without_traces(self):
        for args in (("--json",), ("check", "--json"), ("check", "--wat", "--json"),
                     ("check", "missing.py", "--json"), ("check", ".", "--base", "main", "--json")):
            with self.subTest(args=args):
                result = self.run_cli(*args)
                report = json.loads(result.stdout)
                self.assertEqual((result.returncode, report["status"], report["exit_code"]), (2, "unable", 2))
                self.assertNotIn("Traceback", result.stdout + result.stderr)

    def test_directory_scope_is_named_tests_and_deterministic(self):
        self.write("unit/test_b.py", "def test_b():\n    assert True\n")
        self.write("unit/a_test.py", "def test_a():\n    assert True\n")
        self.write("unit/library.py", "assert True\n")
        self.write("unit/.venv/test_hidden.py", "def test_bad():\n    assert True\n")
        first = self.run_cli("check", "unit", "--json")
        second = self.run_cli("check", "unit", "--json")
        self.assertEqual(first.stdout, second.stdout)
        report = json.loads(first.stdout)
        self.assertEqual([item["path"] for item in report["files"]], ["unit/a_test.py", "unit/test_b.py"])
        self.assertEqual(report["summary"]["blocking"], 2)
        self.assertIn("unit/library.py", report["scope"]["ignored_paths"])

    def test_git_staged_unstaged_and_nonignored_untracked_are_in_scope(self):
        self.init_git()
        self.write("test_staged.py", "def test_staged():\n    assert result == 2\n")
        self.write("test_unstaged.py", "def test_unstaged():\n    assert result == 2\n")
        self.write(".gitignore", "test_ignored.py\n")
        self.commit("synthetic baseline")
        baseline = self.git("rev-parse", "HEAD")
        self.write("test_staged.py", "def test_staged():\n    assert True\n")
        self.git("add", "--", "test_staged.py")
        self.write("test_unstaged.py", "def test_unstaged():\n    assert True\n")
        self.write("test_new.py", "def test_new():\n    assert True\n")
        self.write("test_ignored.py", "def test_ignored():\n    assert True\n")
        index_before = (self.root / ".git/index").read_bytes()
        files_before = {path.name: path.read_bytes() for path in self.root.glob("*.py")}
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["summary"]["blocking"]), (1, 3))
        self.assertEqual(report["scope"]["mode"], "current_worktree_vs_merge_base")
        self.assertEqual((report["scope"]["head"], report["scope"]["merge_base"]), (baseline, baseline))
        self.assertEqual(report["scope"]["worktree_dirty"], True)
        self.assertEqual([item["path"] for item in report["files"]], ["test_new.py", "test_staged.py", "test_unstaged.py"])
        self.assertEqual((self.root / ".git/index").read_bytes(), index_before)
        self.assertEqual({path.name: path.read_bytes() for path in self.root.glob("*.py")}, files_before)
        self.assertEqual(self.git("rev-parse", "HEAD"), baseline)

    def test_selected_base_filters_old_findings_and_records_exact_commits(self):
        self.init_git()
        self.write("test_value.py", "def test_value():\n    assert result == 1\n")
        self.commit("synthetic oldest")
        self.git("branch", "older")
        self.write("test_value.py", "def test_value():\n    assert True\n")
        self.commit("synthetic main")
        main = self.git("rev-parse", "HEAD")
        self.git("checkout", "-b", "candidate")
        self.write("test_value.py", "def test_value():\n    assert True\n    assert 1 == 1\n")
        self.commit("synthetic candidate")
        code, current = self.report("--base", "main")
        self.assertEqual((code, [item["line"] for item in current["findings"]]), (1, [3]))
        self.assertEqual(current["scope"]["merge_base"], main)
        self.assertEqual(current["scope"]["worktree_dirty"], False)
        code, older = self.report("--base", "older")
        self.assertEqual((code, [item["line"] for item in older["findings"]]), (1, [2, 3]))

    def test_git_rename_paths_and_changed_lines_are_preserved(self):
        self.init_git()
        original = "def test_value():\n    assert True\n" + "".join(f"    value_{number} = {number}\n" for number in range(20))
        self.write("test_old.py", original)
        self.commit("synthetic rename baseline")
        new_name = "test_space [Ω].py"
        self.git("mv", "--", "test_old.py", new_name)
        self.write(new_name, original + "    assert 9 == 9\n")
        code, report = self.report("--base", "main")
        self.assertEqual((code, [item["line"] for item in report["findings"]]), (1, [23]))
        self.assertEqual(report["files"][0]["path"], new_name)
        change = report["scope"]["changes"][0]
        self.assertEqual((change["old_path"], change["path"], change["status"][0]), ("test_old.py", new_name, "R"))
        self.assertEqual(report["files"][0]["changed_lines"], [23])

    def test_no_changed_tests_and_deleted_tests_are_explicit_scope(self):
        self.init_git()
        self.write("test_value.py", "def test_value():\n    assert True\n")
        self.commit("synthetic baseline")
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["scope"]["selection"], report["summary"]["files"]), (0, "no_current_test_inputs", 0))
        self.git("rm", "--", "test_value.py")
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["scope"]["changes"][0]["status"]), (0, "D"))

    def test_git_errors_and_untracked_unsupported_tests_are_unable(self):
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["errors"][0]["code"]), (2, "git_error"))
        self.init_git()
        self.write("README.md", "Synthetic fixture\n")
        self.commit("synthetic baseline")
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["errors"], report["scope"]["selection"]), (0, [], "no_current_test_inputs"))
        self.write("test_js.test.js", "not supported")
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["files"][0]["errors"][0]["code"]), (2, "unsupported_language"))
        code, report = self.report("--base", "no-such-ref")
        self.assertEqual((code, report["errors"][0]["code"]), (2, "git_error"))

    def test_external_diff_and_textconv_never_run(self):
        self.init_git()
        self.write("test_value.py", "def test_value():\n    assert actual\n")
        self.write(".gitattributes", "*.py diff=trap\n")
        self.commit("synthetic baseline")
        trap = self.write("trap.py", "from pathlib import Path\nPath('EXECUTED').write_text('unsafe')\nprint('converted')\n")
        command = f'"{sys.executable}" "{trap}"'
        self.git("config", "diff.external", command)
        self.git("config", "diff.trap.textconv", command)
        self.write("test_value.py", "def test_value():\n    assert True\n")
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["summary"]["blocking"]), (1, 1))
        self.assertEqual((self.root / "EXECUTED").exists(), False)

    @unittest.skipIf(os.name == "nt", "Windows filenames cannot contain newline characters")
    def test_git_filename_with_newline_is_nul_safe(self):
        self.init_git()
        self.write("README.md", "Synthetic baseline\n")
        self.commit("synthetic baseline")
        name = "test_line\nbreak.py"
        self.write(name, "def test_value():\n    assert True\n")
        code, report = self.report("--base", "main")
        self.assertEqual((code, report["files"][0]["path"]), (1, name))

    def test_excessive_source_is_explicitly_unable(self):
        self.write("test_large.py", "#" * (1024 * 1024 + 1))
        code, report = self.report("test_large.py")
        self.assertEqual((code, report["files"][0]["errors"][0]["code"]), (2, "source_too_large"))

    def test_symlink_input_is_explicitly_unable(self):
        target = self.write("test_target.py", "def test_value():\n    assert True\n")
        try:
            (self.root / "test_link.py").symlink_to(target)
        except OSError as error:
            self.skipTest(f"Symlink creation unavailable: {error}")
        code, report = self.report("test_link.py")
        self.assertEqual((code, report["files"][0]["errors"][0]["code"]), (2, "unsupported_path"))

    def test_a4_codec_errors_preserve_findings_and_input_hashes(self):
        for name, codec in (("test_base64.py", "base64_codec"), ("test_hex.py", "hex_codec"), ("test_unknown.py", "testslop_unknown_codec")):
            self.write(name, f"# coding: {codec}\ndef test_value():\n    assert actual == expected\n")
        self.write("test_block.py", "def test_value():\n    assert True\n")
        hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in self.root.glob("*.py")}
        code, report = self.report(".")
        self.assertEqual((code, report["status"], report["coverage"]), (2, "unable", "partial"))
        self.assertEqual((report["summary"]["blocking"], report["summary"]["errors"]), (1, 3))
        self.assertEqual({item["path"]: item["sha256"] for item in report["files"]}, hashes)
        self.assertEqual({path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in self.root.glob("*.py")}, hashes)
        self.assertEqual([error["code"] for item in report["files"] for error in item["errors"]], ["decode_error"] * 3)
        markdown = self.run_cli("check", ".")
        self.assertEqual(markdown.returncode, 2)
        self.assertEqual(markdown.stderr, "")
        self.assertIn("TS001", markdown.stdout)
        self.assertIn("decode_error", markdown.stdout)

    def test_a4_custom_failure_and_rebound_receiver_are_valid_counterexamples(self):
        custom = """from unittest import TestCase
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
"""
        rebound = """from unittest import TestCase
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
"""
        default = """from unittest import TestCase as Case
class TestDefault(Case):
    def test_value(case):
        case.assertTrue(True)
        actual, expected = 1, 2
        try:
            case.assertEqual(actual, expected)
        except AssertionError:
            pass
"""
        for name, source in (("test_custom.py", custom), ("test_rebound.py", rebound), ("test_default.py", default)):
            self.write(name, source)
        hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in self.root.glob("*.py")}
        code, report = self.report(".")
        self.assertEqual((code, report["summary"]["blocking"]), (1, 2))
        self.assertEqual([(item["path"], item["rule_id"]) for item in report["findings"]], [("test_default.py", "TS001"), ("test_default.py", "TS002")])
        self.assertEqual({item["path"]: item["sha256"] for item in report["files"]}, hashes)
        self.assertEqual({path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in self.root.glob("*.py")}, hashes)


if __name__ == "__main__":
    unittest.main()
