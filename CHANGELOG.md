# Changelog

## v0.1.0-preview.2 / Python 0.1.0rc2 — candidate 2026-12-12

- Fix TS001 literal `and`/`or` folding to preserve Python's selected operand value, correcting false positives and false negatives in nested literal comparisons.
- Add regression coverage for Python `assert` and standard unittest comparisons; unknown operands remain outside literal-only folding. No new rules or languages.
- The GitHub preview tag maps to Python `0.1.0rc2` under PEP 440. Existing demo/transcript and benchmark artifacts remain the `0.1.0rc1` baseline; this candidate adds no performance measurement or 100 ms guarantee.

## v0.1.0-preview.1 / Python 0.1.0rc1 — candidate 2026-12-12

- Python-only, read-only AST hints for literal assertions, directly swallowed assertions and explicit mock target names.
- Distinguish blocking findings from review hints and unsupported/unable coverage.
- Git current-worktree scope against a recorded merge-base, including staged, unstaged and nonignored untracked tests, raw rename paths, changed lines and source hashes.
- JSON and Markdown reports, synthetic fixtures, package/CLI checks and measured benchmark/demo tooling.
- Report unsupported/non-text codecs as unable; avoid unproved unittest blocking conclusions after explicit failureException customization or receiver rebinding.

This is a local review candidate. Independent reviews, hosted CI and publication are separate gates. There is no JavaScript/Kotlin analysis, mutation engine, automatic rewrite, LLM integration or proof of overall test validity.
