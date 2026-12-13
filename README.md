# testslop

[中文说明](README.zh-CN.md)

[![CI](https://github.com/LeeJUNhao791/testslop/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/LeeJUNhao791/testslop/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LeeJUNhao791/testslop?include_prereleases)](https://github.com/LeeJUNhao791/testslop/releases)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Read-only, explainable static quality hints for Python unittest/pytest source. It parses tests with the standard-library AST; it never imports, executes, or rewrites them. It complements runtime tools such as mutant-capsule, without implementing another mutation engine.

Preview candidate (GitHub tag): **v0.1.0-preview.2**. Python packaging normalizes this spelling to **0.1.0rc2**, which is the wheel/sdist/CLI version. This preview has a narrow supported scope; an exit 0 does not prove that a test is useful or correct.

```sh
python -m pip install .
testslop check --base main --json
testslop check tests
testslop check path/to/test_file.py --json
```

Python 3.11+; standard library only at runtime. Explicit paths work without Git. `--base` requires Git and a repository with a committed HEAD. Choose either a base or explicit paths. Default human output is Markdown; `--json` emits one report.

| Rule | Finding | Level |
| --- | --- | --- |
| TS001 | Literal-only `assert` is truthy, or a recognized standard unittest assertion compares only passing literals | Blocking |
| TS002 | An empty `except` catches `AssertionError` from a direct assertion in its `try` | Blocking |
| TS003 | An explicitly named `sut`, `subject`, or `system_under_test` is directly assigned an imported `Mock`/`MagicMock`/`AsyncMock` and referenced by a later assertion | Review only |

Every finding includes rule ID, path, line/span, rationale, source evidence and a repair hint. TS003 does **not** prove semantic SUT identity; a human must decide whether the mock is appropriate. Ordinary I/O boundary mocks are not flagged just for being mocks.

```python
# Synthetic TS001 example
def test_total():
    assert 1 == 1
```

```text
testslop check fixtures/corpus/test_literals.py
# blocking TS001 fixtures/corpus/test_literals.py:5
# exit 1
```

[Full JSON example](docs/examples/blocking.json) · [Markdown example](docs/examples/blocking.md) · [Rule boundaries](docs/rules.md)

| Exit | Meaning |
| --- | --- |
| 0 | No blocking findings in the declared supported scope; review hints may exist |
| 1 | At least one defined blocking finding, with no input/scope errors |
| 2 | Unable to complete the declared check: invalid arguments, Git/read/parse/encoding errors or unsupported inputs; any findings are still reported |

JSON separates file errors, findings, coverage and scope. Ordering is deterministic for the same bytes and Git state. No changed tests is an explicit empty selection, not a repository-wide clean result. An explicit directory containing no selected test inputs is unable.

`--base main` checks **current worktree bytes** against `merge-base(main, HEAD)`, including staged, unstaged and nonignored untracked tests. It records the resolved base, merge-base, HEAD, dirty state, raw rename paths, changed lines and current-file SHA-256. It does not modify Git's index or branches. External diff and textconv are disabled. Findings are filtered to changed assertion/try/mock-use spans; a pure rename does not revive old findings. Deletions are recorded without trying to scan missing files. Changed lines use byte-line `SequenceMatcher` with `autojunk=False`; they are not claimed to be Git's exact hunk algorithm. Reads are not an atomic snapshot.

Directories and Git mode select `test*.py`/`*_test.py` names. Test-shaped names with other extensions, such as `test_widget.test.js` or `WidgetTest.kt`, produce unable rather than a quiet clean result. Other file names are listed as ignored. Explicit Python file paths can have any name. Common dependency/build/cache directories are excluded in directory mode; [details](docs/rules.md).

Recognized test shapes are module `test_*` functions and methods in `Test*` classes or direct imported `unittest.TestCase` subclasses. Known `pytest.raises`/`assertRaises` contexts, custom assertion helpers, null assertion methods, legitimate expected-exception flow and conditional skips are not treated as inherently bad tests. The preview does not perform runtime collection, reachability proofs, interprocedural analysis or arbitrary alias inference. JavaScript/Kotlin rules, the other proposed rule families, automatic rewriting and LLM integrations are future scope.

Visible receiver rebinding prevents assuming standard unittest methods. TS002 does not infer AssertionError from unittest calls with an explicit `failureException` customization; Python `assert` remains independent. Unsupported/non-text encoding declarations produce unable/2 with per-file errors.

![Edited transcript of real CLI runs against synthetic fixtures](docs/demo.gif)

The 15-second GIF is an **edited transcript** of actual CLI commands using explicitly synthetic fixtures, with edited layout/timing. It is not a recording of a real pull request, device, or terminal UI. [Captured commands/output](docs/demo-transcript.json). [Measured benchmark and method](docs/benchmark.md); 100 ms is an aspiration, not a latency guarantee.

The demo, transcript and benchmark artifacts remain the **0.1.0rc1 baseline**. This candidate has no new performance measurements.

```sh
python -m unittest discover -s tests -v
testslop check tests --json
python -m pip install build
python -m build
python tools/verify_packages.py
```

The CI definition covers Linux/Windows and Python 3.11/3.13; hosted results must be checked separately from local evidence. See [contributing](CONTRIBUTING.md), [security](SECURITY.md), and the [MIT license](LICENSE).
