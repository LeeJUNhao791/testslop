"""Install both built distributions in separate environments and check real entry points."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def run(command, env, **kwargs):
    return subprocess.run(command, env=env, cwd=ROOT, check=True, **kwargs)


def main():
    artifacts = sorted((ROOT / "dist").glob("*.whl")) + sorted((ROOT / "dist").glob("*.tar.gz"))
    if len(artifacts) != 2:
        raise SystemExit("Build exactly one wheel and one sdist in dist/ first.")
    scratch = ROOT / ".cache" / "package-check"
    scratch.mkdir(parents=True, exist_ok=True)
    tmp = scratch / "tmp"
    tmp.mkdir(exist_ok=True)
    env = dict(os.environ, TMP=str(tmp), TEMP=str(tmp), TMPDIR=str(tmp),
               PIP_CACHE_DIR=str(ROOT / ".cache" / "pip"), PIP_DISABLE_PIP_VERSION_CHECK="1")
    env.pop("PYTHONPATH", None)
    source_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (ROOT / "src/testslop").glob("*.py")}
    inputs = sorted((ROOT / "fixtures").rglob("*")) + sorted((ROOT / "tests").glob("*.py"))
    input_hashes = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs if path.is_file()}
    results = []
    for artifact in artifacts:
        if artifact.suffix == ".whl":
            with zipfile.ZipFile(artifact) as archive:
                names = archive.namelist()
                licenses = [name for name in names if name.endswith("/licenses/LICENSE")]
                if len(licenses) != 1 or archive.read(licenses[0]) != (ROOT / "LICENSE").read_bytes():
                    raise SystemExit("Wheel lacks the MIT license file.")
        else:
            with tarfile.open(artifact) as archive:
                names = archive.getnames()
                for suffix in ("/LICENSE", "/pyproject.toml", "/tests/test_scanner.py", "/tests/test_cli.py"):
                    if not any(name.endswith(suffix) for name in names):
                        raise SystemExit(f"sdist missing {suffix}")
                license_name = next(name for name in names if name.endswith("/LICENSE"))
                if archive.extractfile(license_name).read() != (ROOT / "LICENSE").read_bytes():
                    raise SystemExit("sdist license does not match the source.")
                if any(part in {".git", ".cache", "evidence", "final"} for name in names for part in Path(name).parts):
                    raise SystemExit("sdist contains private/cache data.")
        with tempfile.TemporaryDirectory(prefix="install-", dir=scratch) as directory:
            environment = Path(directory) / "venv"
            venv.EnvBuilder(with_pip=True).create(environment)
            scripts = environment / ("Scripts" if os.name == "nt" else "bin")
            python = scripts / ("python.exe" if os.name == "nt" else "python")
            entry = scripts / ("testslop.exe" if os.name == "nt" else "testslop")
            run([str(python), "-m", "pip", "install", "--no-deps", str(artifact)], env)
            run([str(python), "-m", "pip", "check"], env)
            version = run([str(entry), "--version"], env, capture_output=True, text=True).stdout.strip()
            if version != "testslop 0.1.0rc2":
                raise SystemExit(f"Unexpected installed version: {version}")
            code = "import hashlib,json,pathlib,testslop; from importlib.metadata import metadata; p=pathlib.Path(testslop.__file__).parent; m=metadata('testslop'); print(json.dumps({'hashes': {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in p.glob('*.py')}, 'dependencies': m.get_all('Requires-Dist', []), 'license':m.get('License-Expression')}))"
            installed = json.loads(run([str(python), "-B", "-I", "-c", code], env, capture_output=True, text=True).stdout)
            if installed["hashes"] != source_hashes or installed["dependencies"] or installed["license"] != "MIT":
                raise SystemExit("Installed source identity/runtime dependency check failed.")
            checks = []
            for path, expected in (("fixtures/corpus", 1), ("fixtures/corpus/test_boundary.py", 0),
                                   ("fixtures/corpus/test_hint.py", 0), ("fixtures/unsupported", 2), ("tests", 0),
                                   ("fixtures/regressions/test_nontext_codec.py", 2),
                                   ("fixtures/regressions/test_custom_failure.py", 0),
                                   ("fixtures/regressions/test_rebound_receiver.py", 0),
                                   ("fixtures/regressions/test_default_swallow.py", 1)):
                completed = subprocess.run([str(entry), "check", path, "--json"], cwd=ROOT, env=env,
                                           capture_output=True, text=True, timeout=30)
                result = json.loads(completed.stdout)
                if completed.returncode != expected or result["exit_code"] != expected or completed.stderr:
                    raise SystemExit(f"Installed CLI check failed: {artifact.name}: {path}: {completed.stderr}")
                inspected = {item["path"]: item["sha256"] for item in result["files"]}
                if any(input_hashes.get(name) != digest for name, digest in inspected.items()):
                    raise SystemExit("Installed CLI source hash does not match the fixed input.")
                checks.append({"path": path, "exit_code": completed.returncode, "summary": result["summary"], "input_sha256": inspected,
                               "rules": [item["rule_id"] for item in result["findings"]]})
            if any(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest for name, digest in input_hashes.items()):
                raise SystemExit("Installed CLI changed an input fixture/test.")
            results.append({"artifact": artifact.name, "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                            "version": version, "installed_source_matches": True, "runtime_dependencies": [], "inputs_unchanged": True,
                            "input_sha256": input_hashes, "checks": checks})
    print(json.dumps({"verified": results}, indent=2))


if __name__ == "__main__":
    main()
