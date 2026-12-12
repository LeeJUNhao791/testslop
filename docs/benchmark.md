# Measured synthetic benchmark

Python 3.11.4; Windows-10-10.0.26300-SP0.
Fixed original MIT synthetic corpus: 6 files, 1615 bytes. Two blocking findings and one review hint in every process sample.

| Measurement | Samples | Git included | P50 ms | P95 ms |
| --- | ---: | --- | ---: | ---: |
| warm_in_process | 101 | false | 0.741 | 0.943 |
| cold_process_explicit | 11 | false | 113.918 | 194.887 |
| cold_process_git | 11 | true | 389.245 | 484.248 |

perf_counter_ns; p50 median; p95 nearest rank; process-cold means a fresh interpreter, not flushed OS caches; no samples dropped.

Warm in-process uses preloaded bytes and includes AST parsing/rules; it excludes file I/O, interpreter startup and report serialization. Both process measurements include those costs. Git setup is outside the timed samples; Git mode includes scope resolution, status, untracked selection and scanning. No OS cache flush or production workload is claimed.

100 ms remains an aspiration, not a product speed guarantee. These numbers only describe this small corpus and machine. [Raw samples and source hashes](benchmark.json). Reproduce with `python tools/benchmark.py` from an installed checkout.
