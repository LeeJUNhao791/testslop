# Synthetic fixtures

All files here are original MIT-licensed fixtures for this project. They are not taken from a real pull request or a user repository. The scanner reads them as data; it does not run them.

`corpus/` is the fixed six-file benchmark/demo corpus: two blocking findings, one review hint, and valid I/O-mock/null/expected-exception/platform examples. `unsupported/` deliberately includes malformed Python and unsupported JavaScript, producing exit 2.

The pytest source illustrates parsing without a pytest runtime dependency. `test_swallowed.py` and `test_literals.py` intentionally illustrate the defects being reported. These are not an independently validated application test suite.

`regressions/` preserves synthetic A4 counterexamples for unsupported encoding, customized unittest failure exceptions and rebound receivers, plus a default unittest positive case. They are static scanner inputs, not imported/executed tests. The benchmark corpus is unchanged.
