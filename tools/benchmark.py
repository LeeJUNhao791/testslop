"""Measure a fixed synthetic corpus. Fresh processes are not OS cold-cache measurements."""

import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

from testslop.scanner import scan_source


ROOT = Path(__file__).resolve().parents[1]


def summary(samples, git_included, command):
    ordered = sorted(samples)
    return {"samples": len(samples), "p50_ms": round(statistics.median(samples), 3),
            "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3),
            "samples_ms": [round(value, 6) for value in samples], "git_included": git_included, "command": command}


def main():
    corpus = sorted((ROOT / "fixtures/corpus").glob("*.py"))
    sources = [(path.name, path.read_bytes()) for path in corpus]
    hashes = {name: hashlib.sha256(source).hexdigest() for name, source in sources}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_OPTIONAL_LOCKS="0")
    env.pop("PYTHONPATH", None)

    def process(cwd, args):
        started = time.perf_counter_ns()
        result = subprocess.run([sys.executable, "-B", "-I", "-m", "testslop", "check", *args, "--json"],
                                cwd=cwd, env=env, capture_output=True, timeout=30)
        elapsed = (time.perf_counter_ns() - started) / 1_000_000
        report = json.loads(result.stdout)
        if (result.returncode, report["summary"]["blocking"], report["summary"]["review"]) != (1, 2, 1):
            raise SystemExit(f"Unexpected benchmark findings: {report}")
        return elapsed

    for name, source in sources:
        scan_source(source, name)
    warm = []
    for _ in range(101):
        started = time.perf_counter_ns()
        for name, source in sources:
            scan_source(source, name)
        warm.append((time.perf_counter_ns() - started) / 1_000_000)
    cold = [process(ROOT, ["fixtures/corpus"]) for _ in range(11)]
    scratch = ROOT / ".cache" / "benchmark"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        repo = Path(directory)
        for args in (("init", "-b", "main"),):
            subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
        (repo / "README.md").write_text("Synthetic benchmark baseline; tests are untracked inputs.\n", encoding="utf-8")
        subprocess.run(["git", "add", "--", "README.md"], cwd=repo, env=env, check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=Synthetic Fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-m", "Synthetic benchmark baseline"], cwd=repo, env=env, check=True, capture_output=True)
        for path in corpus:
            shutil.copyfile(path, repo / path.name)
        git_samples = [process(repo, ["--base", "main"]) for _ in range(11)]
        if {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in hashes} != hashes:
            raise SystemExit("Benchmark input was changed.")
    result = {"corpus": "original MIT synthetic fixtures/corpus/*.py", "files": len(sources),
              "bytes": sum(len(source) for _, source in sources), "sha256": hashes,
              "python": platform.python_version(), "platform": platform.platform(),
              "method": "perf_counter_ns; p50 median; p95 nearest rank; process-cold means a fresh interpreter, not flushed OS caches; no samples dropped",
              "measurements": {
                  "warm_in_process": summary(warm, False, "scan_source on preloaded bytes, parse + rules; excludes file I/O/process/JSON"),
                  "cold_process_explicit": summary(cold, False, "python -B -I -m testslop check fixtures/corpus --json"),
                  "cold_process_git": summary(git_samples, True, "python -B -I -m testslop check --base main --json; synthetic untracked corpus")}}
    (ROOT / "docs/benchmark.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = ["# Measured synthetic benchmark", "", f"Python {result['python']}; {result['platform']}.",
             f"Fixed original MIT synthetic corpus: {result['files']} files, {result['bytes']} bytes. Two blocking findings and one review hint in every process sample.", "",
             "| Measurement | Samples | Git included | P50 ms | P95 ms |", "| --- | ---: | --- | ---: | ---: |"]
    for name, item in result["measurements"].items():
        lines.append(f"| {name} | {item['samples']} | {str(item['git_included']).lower()} | {item['p50_ms']} | {item['p95_ms']} |")
    lines += ["", result["method"] + ".", "",
              "Warm in-process uses preloaded bytes and includes AST parsing/rules; it excludes file I/O, interpreter startup and report serialization. Both process measurements include those costs. Git setup is outside the timed samples; Git mode includes scope resolution, status, untracked selection and scanning. No OS cache flush or production workload is claimed.",
              "", "100 ms remains an aspiration, not a product speed guarantee. These numbers only describe this small corpus and machine. [Raw samples and source hashes](benchmark.json). Reproduce with `python tools/benchmark.py` from an installed checkout."]
    (ROOT / "docs/benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
