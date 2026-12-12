# testslop approved MVP implementation plan

Approved scope: `../PLAN.md`, 2026-12-12, plus Root's clarification that Git mode checks the current worktree, including staged, unstaged and nonignored untracked tests.

Assumptions and tradeoffs:

- Python 3.11+ and the standard library at runtime. Parse source with `ast`; never import or execute scanned files.
- Only literal assertions and empty handlers swallowing direct assertions can block. Explicit mock bindings named `sut`, `subject`, or `system_under_test` are review hints, because source syntax cannot prove semantic identity.
- Recognize module `test_*` functions, methods in `Test*` classes, and direct imported `unittest.TestCase` subclasses. Dynamic collection and inherited helper semantics are outside this preview.
- `--base REF` compares current bytes to `merge-base(REF, HEAD)`. Record commits, raw rename paths, changed lines, dirty state and file hashes. Read Git only; disable external diff/textconv and optional index refresh.
- Explicit paths support fixtures outside Git. Errors and unsupported test inputs produce exit 2 with per-file coverage; findings use exit 1; exit 0 is limited to declared scope.
- Candidate label is `v0.1.0-preview.1`; Python packaging normalizes the preview spelling to `0.1.0rc1`.

1. Scanner regression tests before rules: literal truth, valid null/exception/IO mocks, aliases/shadowing and exception flow. Run the tests against the empty scanner, retain RED; implement narrow rules, retain GREEN.
2. CLI and scope tests before scope implementation: real subprocesses and temporary Git repos, 0/1/2, JSON/Markdown consistency, parse/unsupported errors, paths/rename/new/staged/unstaged files, selected base and unchanged inputs/index. Retain RED then GREEN.
3. Add package/docs/templates/CI and genuine synthetic CLI examples. Verify wheel and sdist installation in isolated E-drive environments. Record cold/warm P50/P95 on a fixed, hashed corpus and an explicitly edited 15-second transcript GIF from real CLI output.
4. Self-check new tests, rerun full suite/build/installed CLI, freeze a Git commit/tree and archive source plus SHA256SUMS. Hand over to independent scope and quality reviewers; no remote publishing by this author.

Success checks: `python -m unittest discover -s tests -v`, `python -m testslop check tests --json`, installed entry point, reproducible report hashes and archive identity. CI jobs and independent reviews remain separate evidence gates.
