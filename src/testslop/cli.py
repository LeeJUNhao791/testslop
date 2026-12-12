"""CLI reports only what its narrow static rules inspected."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from . import __version__
from .scanner import scan_source
from .scope import ScopeError, explicit_scope, git_scope


LIMITATIONS = [
    "Static syntax hints do not prove overall test validity, collection, reachability, or runtime behavior.",
    "Only module test_* functions and methods in Test* classes/direct imported unittest.TestCase subclasses are recognized.",
    "No interprocedural/custom assertion analysis, dynamic collection, JS/Kotlin rules, rewriting, or mutation engine.",
    "TS003 is review-only; syntax cannot establish semantic system-under-test identity.",
    "Known raises/assertRaises contexts are excluded; null assertion methods are not treated as slop.",
    "Unittest swallowing requires no visible failureException customization; explicit receiver rebinding prevents standard-method identity.",
    "Git findings are restricted to changed assertion/try/mock-use spans; unchanged test flaws are outside this scope.",
    "Current worktree reads are not an atomic snapshot; hashes identify the bytes actually inspected.",
]


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def parser():
    result = Parser(prog="testslop", description="Read-only Python test quality hints; no scanned code is executed.")
    result.add_argument("--version", action="version", version=f"testslop {__version__}")
    commands = result.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="Check explicit paths or current Git changes against a base")
    check.add_argument("paths", nargs="*", help="Python files or directories (test-named files in directories)")
    check.add_argument("--base", metavar="REF", help="Compare current worktree, staged and untracked tests to merge-base(REF, HEAD)")
    check.add_argument("--json", action="store_true", help="Emit one deterministic JSON report")
    return result


def file_report(request):
    source = request.get("source", b"")
    error = request.get("error")
    if not error and Path(request["path"]).suffix.lower() != ".py":
        error = {"code": "unsupported_language", "message": "This preview supports Python source only; this input was not analyzed."}
    if error:
        result = {"path": request["path"], "status": "error", "bytes": len(source),
                  "sha256": hashlib.sha256(source).hexdigest() if "source" in request else None,
                  "test_functions": 0, "assertions_analyzed": 0, "findings": [], "errors": [error]}
    else:
        result = scan_source(source, request["path"], request.get("changed_lines"))
    result["changed_lines"] = sorted(request["changed_lines"]) if request.get("changed_lines") is not None else None
    return result


def report(scope, files, errors):
    findings = sorted([finding for item in files for finding in item["findings"]],
                      key=lambda item: (item["path"], item["line"], item["column"], item["rule_id"]))
    blocking = sum(item["severity"] == "blocking" for item in findings)
    error_count = len(errors) + sum(len(item["errors"]) for item in files)
    code = 2 if error_count else (1 if blocking else 0)
    checked = sum(item["status"] == "checked" for item in files)
    coverage = "partial" if error_count and checked else ("none" if error_count else "complete_for_supported_scope")
    return {"schema_version": 1, "tool_version": __version__, "status": {0: "ok", 1: "findings", 2: "unable"}[code],
            "exit_code": code, "coverage": coverage, "scope": scope,
            "summary": {"files": len(files), "checked_files": checked, "test_functions": sum(item["test_functions"] for item in files),
                        "blocking": blocking, "review": sum(item["severity"] == "review" for item in findings), "errors": error_count},
            "files": files, "findings": findings, "errors": errors, "limitations": LIMITATIONS}


def markdown(result):
    summary = result["summary"]
    lines = [f"# testslop: {result['status']} (exit {result['exit_code']})", "",
             f"Scope: {result['scope']['mode']}; coverage: {result['coverage']}.",
             f"files={summary['files']}, tests={summary['test_functions']}, blocking={summary['blocking']}, review={summary['review']}, errors={summary['errors']}."]
    if result["scope"].get("selection") == "no_current_test_inputs":
        lines += ["", "No current test inputs selected. This is not a repository-wide clean result."]
    if "merge_base" in result["scope"]:
        scope = result["scope"]
        lines += [f"Base commit: `{scope['base_commit']}`; merge-base: `{scope['merge_base']}`; HEAD: `{scope['head']}`.",
                  f"Current worktree dirty: {str(scope['worktree_dirty']).lower()}; current-file hashes are in the JSON report."]
    for finding in result["findings"]:
        lines += ["", f"- **{finding['severity']} {finding['rule_id']}** `{finding['path']}:{finding['line']}`: {finding['rationale']}",
                  f"  Evidence: `{finding['evidence'].replace('`', chr(39)).replace(chr(10), ' ')}`",
                  f"  Repair: {finding['repair_hint']}"]
    for error in result["errors"]:
        lines += ["", f"- **unable {error['code']}**: {error['message']}"]
    for item in result["files"]:
        for error in item["errors"]:
            lines += ["", f"- **unable {error['code']}** `{item['path']}`: {error['message']}"]
    lines += ["", "Exit 0 means no blocking findings in the declared supported scope. Static hints do not prove test validity."]
    return "\n".join(lines)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    json_output = "--json" in argv
    try:
        args = parser().parse_args(argv)
        if bool(args.base) == bool(args.paths):
            raise UsageError("Choose either --base REF or explicit files/directories.")
        if args.base:
            scope, requests, errors = git_scope(args.base, Path.cwd())
        else:
            scope, requests, errors = explicit_scope(args.paths, Path.cwd())
        result = report(scope, [file_report(item) for item in requests], errors)
    except UsageError as error:
        result = report({"mode": "invalid_arguments"}, [], [{"code": "usage_error", "message": str(error)}])
    except ScopeError as error:
        result = report({"mode": "current_worktree_vs_merge_base"}, [], [{"code": "git_error", "message": str(error)}])
    except (OSError, ValueError, RecursionError) as error:
        result = report({"mode": "unable"}, [], [{"code": "input_error", "message": str(error)}])
    print(json.dumps(result, ensure_ascii=True, indent=2) if json_output else markdown(result))
    return result["exit_code"]
