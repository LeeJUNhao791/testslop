"""Read-only file selection and current-worktree Git scope."""

import difflib
import os
from pathlib import Path
import stat
import subprocess

from .scanner import MAX_SOURCE_BYTES

EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", ".tox", ".nox", "node_modules", "build", "dist", ".testslop-tmp", ".cache"}


class ScopeError(Exception):
    pass


def test_name(path):
    name = Path(path).name.lower()
    stem = Path(name).stem
    return (name.startswith("test") or stem.endswith("_test") or ".test." in name or ".spec." in name
            or (Path(name).suffix != ".py" and stem.endswith(("test", "spec")))
            or "__tests__" in Path(path).parts)


def display(path, root):
    return Path(os.path.relpath(path, root)).as_posix()


def read_request(path, label, changed_lines=None):
    request = {"path": label, "changed_lines": changed_lines}
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            request["error"] = {"code": "unsupported_path", "message": "Only regular source files are supported; symlinks are not followed."}
        else:
            request["source"] = path.read_bytes()
    except OSError as error:
        request["error"] = {"code": "read_error", "message": str(error)}
    return request


def explicit_scope(paths, cwd):
    scope = {"mode": "explicit_paths", "path_basis": "working_directory", "line_scope": "all", "ignored_paths": []}
    selected = {}
    for supplied in paths:
        path = Path(os.path.abspath(cwd / supplied))
        if path.is_dir() and not path.is_symlink():
            def walk_error(error):
                label = display(Path(error.filename), cwd)
                selected[label] = {"path": label, "error": {"code": "read_error", "message": str(error)}}

            for directory, dirs, files in os.walk(path, followlinks=False, onerror=walk_error):
                dirs.sort()
                files.sort()
                for name in dirs[:]:
                    child = Path(directory) / name
                    if name in EXCLUDED_DIRS:
                        dirs.remove(name)
                        scope["ignored_paths"].append(display(child, cwd) + "/")
                    elif child.is_symlink():
                        dirs.remove(name)
                        label = display(child, cwd)
                        selected[label] = read_request(child, label)
                for name in files:
                    child = Path(directory) / name
                    label = display(child, cwd)
                    if test_name(label):
                        selected[label] = read_request(child, label)
                    else:
                        scope["ignored_paths"].append(label)
        else:
            label = display(path, cwd)
            selected[label] = read_request(path, label)
    scope["ignored_paths"] = sorted(set(scope["ignored_paths"]))
    scope["selection"] = "selected_tests" if selected else "no_current_test_inputs"
    errors = [] if selected else [{"code": "empty_scope", "message": "No test-named source files found in the explicit directory scope."}]
    return scope, [selected[key] for key in sorted(selected)], errors


def git(cwd, *args):
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        result = subprocess.run(["git", "--no-pager", "--literal-pathspecs", *args], cwd=cwd, env=env,
                                capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ScopeError(f"Git could not complete: {error}") from None
    if result.returncode:
        message = result.stderr.decode("utf-8", "replace").strip()[:500]
        raise ScopeError(f"Git exited {result.returncode}: {message}")
    return result.stdout


def raw_changes(raw):
    fields = raw.split(b"\0")
    changes = []
    index = 0
    while index < len(fields) and fields[index]:
        header = fields[index].decode("ascii").split()
        old_mode, new_mode, old_oid, new_oid, status = header
        old_path = fields[index + 1].decode("utf-8", "surrogateescape")
        index += 2
        path = old_path
        if status[0] in "RC":
            path = fields[index].decode("utf-8", "surrogateescape")
            index += 1
        changes.append({"path": path, "old_path": old_path, "status": status,
                        "old_mode": old_mode.lstrip(":"), "new_mode": new_mode,
                        "base_blob": old_oid, "index_blob": new_oid})
    return changes


def changed_lines(before, after):
    matcher = difflib.SequenceMatcher(None, before.splitlines(keepends=True), after.splitlines(keepends=True), autojunk=False)
    return {line for operation, _, _, start, end in matcher.get_opcodes()
            if operation in {"insert", "replace"} for line in range(start + 1, end + 1)}


def git_scope(base, cwd):
    root = Path(os.fsdecode(git(cwd, "rev-parse", "--show-toplevel")).rstrip("\r\n"))
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
    base_commit = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode("ascii").strip()
    merge_base = git(root, "merge-base", base_commit, head).decode("ascii").strip()
    raw = git(root, "diff", "--raw", "-z", "--find-renames", "--no-ext-diff", "--no-textconv",
              "--ignore-submodules=none", merge_base, "--")
    changes = raw_changes(raw)
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    known = {change["path"] for change in changes}
    for path_bytes in untracked.split(b"\0"):
        if path_bytes:
            path = path_bytes.decode("utf-8", "surrogateescape")
            if path not in known:
                changes.append({"path": path, "old_path": None, "status": "?", "old_mode": "000000",
                                "new_mode": None, "base_blob": None, "index_blob": None})
    changes.sort(key=lambda change: change["path"])
    dirty = bool(git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none"))
    scope = {"mode": "current_worktree_vs_merge_base", "path_basis": "repository_root", "line_scope": "changed_spans",
             "base_ref": base, "base_commit": base_commit, "head": head, "merge_base": merge_base,
             "worktree_dirty": dirty, "changes": changes, "ignored_paths": [],
             "changed_line_algorithm": "byte-line SequenceMatcher, autojunk=False; insert/replace destination lines"}
    selected = []
    for change in changes:
        label = change["path"]
        if not test_name(label):
            scope["ignored_paths"].append(label)
            continue
        if change["status"] == "D":
            continue
        request = read_request(root / label, label)
        if "source" in request and len(request["source"]) <= MAX_SOURCE_BYTES:
            if change["old_mode"] == "000000":
                before = b""
            else:
                before = git(root, "cat-file", "blob", f"{merge_base}:{change['old_path']}")
            if len(before) > MAX_SOURCE_BYTES:
                request["error"] = {"code": "base_source_too_large", "message": "The base source exceeds the 1 MiB supported diff scope."}
            else:
                request["changed_lines"] = changed_lines(before, request["source"])
        selected.append(request)
    scope["selection"] = "selected_tests" if selected else "no_current_test_inputs"
    return scope, selected, []
