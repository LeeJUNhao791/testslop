# Preview rule boundaries

These are local syntax findings, not a verdict on the usefulness of an entire test. Scanned source is never imported, executed or rewritten.

## TS001: passing literal assertion

Fold only Python literal data, `not`, literal boolean operations and literal equality/order/membership comparisons. Do not fold names, calls, arithmetic or identity (`is`) comparisons. `assert result == result` is not proved true: NaN and custom equality are counterexamples. False constant assertions are not classified as passing assertions.

Recognized unittest methods are `assertTrue`/`assertFalse`, equality/inequality, order and membership methods. Their receiver must be an ordinary undecorated method's first parameter in a single direct imported `unittest.TestCase` subclass. Import aliases are supported; rebindings, class/instance overrides, explicit standard-method mutations, mixins/metaclasses and decorators prevent assuming that receiver's standard assertion identity. Null assertion methods are not TS001 candidates. This deliberately misses some real issues.

Name bindings are conservative across the whole function: assignments/deletions, imports, local function/class definitions, exception targets and structural-pattern captures all invalidate a receiver of that name. The original parameter alone does not invalidate it. This avoids assuming a rebound local object still has unittest assertion methods; it can also miss calls made before the rebinding.

## TS002: swallowed direct assertion

Require a direct Python `assert` or a recognized standard unittest assertion/fail call in the try body, no `else` or `finally`, and the first statically matching handler must consist only of `pass`, ellipsis or string expressions. Catching built-in `AssertionError`, `Exception`, `BaseException` or bare except qualifies; imported aliases of builtins are supported. A preceding unknown handler or a shadowed exception name prevents a blocking conclusion.

Unittest calls qualify only when there is no visible `failureException` customization on the class, instance, standard TestCase or named subclass. Any such explicit customization suppresses the unittest-call TS002 conclusion, without inferring the custom exception hierarchy or even treating a reset to AssertionError specially. Python `assert` still raises AssertionError independently, and literal passing assertions remain TS001 candidates. Arbitrary dynamic mutation/alias inference remains outside scope.

Do not infer that a call raises AssertionError. Do not chase assertions inside helper functions or nested conditional/with blocks. A handler that logs, re-raises, fails or otherwise has nonempty behavior is not this rule's empty-handler pattern. Legitimate `try/except ValueError/else: fail` and assertion-exception contracts with an `else` are not flagged. Broader exception-flow analysis is outside this preview.

## TS003: explicit mock target name

Only direct, single-write assignments inside recognized tests qualify: `sut`, `subject` or `system_under_test` assigned a directly imported `unittest.mock.Mock`, `MagicMock` or `AsyncMock` (including import aliases), with a later assertion referencing that name. This is always review-only. No patch-string target inference, arbitrary factory inference or semantic SUT identity is claimed. Rebinding an import or assigning the target more than once suppresses the hint.

## Scope and coverage

- Select module `test_*` functions and methods in `Test*` classes or direct imported `unittest.TestCase` subclasses. Do not follow nested helper definitions or dynamic collection. Asynchronous function syntax is parsed.
- Skip known `pytest.raises` and recognized unittest `assertRaises/assertRaisesRegex` context bodies. No absence-of-assertion rule is implemented, so custom helpers and conditional skips are not inherently findings.
- Explicit files must be regular Python source, valid under the running interpreter, no larger than 1 MiB. Honor Python text-encoding cookies; registered non-text codecs and unknown codecs are decode errors, not findings or uncaught tracebacks. Symlinks, parse/encoding failures, unsupported languages and files with no recognized test functions are unable.
- Directory mode selects test-shaped names and excludes `.git`, `.venv`, `venv`, `__pycache__`, `.tox`, `.nox`, `node_modules`, `build`, `dist`, `.testslop-tmp` and `.cache`. It does not infer custom pytest filename configuration. Explicitly requested files are not excluded by directory name.
- Git mode uses NUL-delimited raw paths, rename detection and nonignored untracked files; reads current bytes and the merge-base blob. It neither changes the index/branches nor runs external diff/textconv. Newline/Unicode/pathspec characters are handled as file names. Git mode does not use directory-mode cache exclusions; Git's nonignored file set is the scope.
- Changed lines are destination insert/replace lines from byte-line SequenceMatcher without autojunk. TS001 uses the assertion's span, TS002 the try's span, TS003 the assignment through the referenced assertion span. Pure deletions do not create destination lines. Parsing still covers the whole current selected file, so parse errors are not hidden by line filtering.
- `coverage=complete_for_supported_scope` describes only these rules and shapes. It does not prove collection, reachability, absence of dynamic overrides, dependency behavior, device behavior or useful coverage. Current filesystem reads are not atomic.

No other rule families, JS/Kotlin analysis, mutation engine, automatic rewrite, paid API or LLM integration are included.
