# Contributing

Use Python 3.11 or later. The runtime depends only on the standard library; building needs setuptools/wheel and the `build` frontend.

```sh
python -m pip install . build
python -m unittest discover -s tests -v
testslop check tests --json
python -m build
python tools/verify_packages.py
```

Add a failing regression before changing rule behavior. Test the actual parser and CLI, with a valid counterexample beside each new finding. Scanned source must never be imported, executed, or rewritten. Keep new rules narrow and document false-negative boundaries. A convincing heuristic is a review hint unless the evidence proves the claimed local condition.

Use synthetic, redacted examples. Do not commit real customer paths, source secrets, temporary repositories, environments or caches. File ordering and JSON output must remain deterministic. Git scope tests must include unchanged-input/index checks.

Benchmark with `python tools/benchmark.py`; it writes `docs/benchmark.json` and requires Git. The demo renderer (`python tools/record_demo.py`) additionally needs Pillow; Pillow is a documentation tool, not a runtime dependency. Do not claim a measured microbenchmark proves production latency or test validity.
