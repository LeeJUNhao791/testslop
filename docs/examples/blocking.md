# testslop: findings (exit 1)

Scope: explicit_paths; coverage: complete_for_supported_scope.
files=1, tests=1, blocking=1, review=0, errors=0.

- **blocking TS001** `fixtures/corpus/test_literals.py:5`: This assertion's literal-only condition is always truthy when evaluated.
  Evidence: `assert 1 == 1`
  Repair: Assert the actual observable result against an independent expected value.

Exit 0 means no blocking findings in the declared supported scope. Static hints do not prove test validity.
