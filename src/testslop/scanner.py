"""Conservative syntax rules. Scanned source is data, never imported or executed."""

import ast
import builtins
import hashlib
import io
import operator
import tokenize


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
MAX_SOURCE_BYTES = 1024 * 1024
MOCKS = {"unittest.mock.Mock", "unittest.mock.MagicMock", "unittest.mock.AsyncMock"}
TARGET_NAMES = {"sut", "subject", "system_under_test"}
ASSERT_METHODS = {
    "assertTrue", "assertFalse", "assertEqual", "assertNotEqual", "assertIs", "assertIsNot",
    "assertIsNone", "assertIsNotNone", "assertIn", "assertNotIn", "assertIsInstance",
    "assertNotIsInstance", "assertAlmostEqual", "assertNotAlmostEqual", "assertGreater",
    "assertGreaterEqual", "assertLess", "assertLessEqual", "assertRegex", "assertNotRegex",
    "assertCountEqual", "assertSequenceEqual", "assertListEqual", "assertTupleEqual",
    "assertSetEqual", "assertDictEqual", "assertMultiLineEqual", "fail",
}
COMPARISONS = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
    ast.Gt: operator.gt, ast.GtE: operator.ge, ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}
UNIT_COMPARISONS = {
    "assertEqual": operator.eq, "assertNotEqual": operator.ne,
    "assertGreater": operator.gt, "assertGreaterEqual": operator.ge,
    "assertLess": operator.lt, "assertLessEqual": operator.le,
    "assertIn": lambda a, b: a in b, "assertNotIn": lambda a, b: a not in b,
}


class Bindings(ast.NodeVisitor):
    """Whole-scope conservative binding collection; any rebinding hides an import."""

    def __init__(self, body, parent=None, parameters=()):
        self.parent = parent
        self.names = {name: None for name in parameters}
        self.assigned = set()
        self.writes = {}
        self.star = False
        for node in body:
            self.visit(node)

    def bind(self, name, value=None):
        self.assigned.add(name)
        self.writes[name] = self.writes.get(name, 0) + 1
        if name in self.names:
            self.names[name] = None
        else:
            self.names[name] = value

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bind(node.id)

    def visit_Import(self, node):
        for alias in node.names:
            self.bind(alias.asname or alias.name.split(".")[0], alias.name if alias.asname else alias.name.split(".")[0])

    def visit_ImportFrom(self, node):
        for alias in node.names:
            if alias.name == "*":
                self.star = True
            else:
                self.bind(alias.asname or alias.name, f"{node.module}.{alias.name}" if not node.level else None)

    def visit_FunctionDef(self, node):
        self.bind(node.name)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass

    def visit_ExceptHandler(self, node):
        if node.name:
            self.bind(node.name)
        self.generic_visit(node)

    visit_MatchAs = visit_ExceptHandler
    visit_MatchStar = visit_ExceptHandler

    def visit_MatchMapping(self, node):
        if node.rest:
            self.bind(node.rest)
        self.generic_visit(node)

    def resolve(self, node):
        if isinstance(node, ast.Name):
            if node.id in self.names:
                return self.names[node.id]
            if self.star:
                return None
            if self.parent:
                return self.parent.resolve(node)
            return f"builtins.{node.id}" if hasattr(builtins, node.id) else None
        if isinstance(node, ast.Attribute):
            base = self.resolve(node.value)
            return f"{base}.{node.attr}" if base else None
        return None


def literal(node):
    """Evaluate only literal data and comparisons, not names, calls or operators with side effects."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not literal(node.operand)
    if isinstance(node, ast.BoolOp):
        values = [literal(value) for value in node.values]
        for value in values:
            if isinstance(node.op, ast.And) and not value:
                return value
            if isinstance(node.op, ast.Or) and value:
                return value
        return values[-1]
    if isinstance(node, ast.Compare):
        values = [literal(value) for value in [node.left, *node.comparators]]
        for left, op, right in zip(values, node.ops, values[1:]):
            if type(op) not in COMPARISONS:
                raise ValueError("identity comparison is not folded")
            if not COMPARISONS[type(op)](left, right):
                return False
        return True
    return ast.literal_eval(node)


def inert(body):
    return all(isinstance(node, ast.Pass) or (
        isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        and (node.value.value is Ellipsis or isinstance(node.value.value, str))
    ) for node in body)


class Rules(ast.NodeVisitor):
    def __init__(self, source, report, bindings, receiver=None, overrides=()):
        self.source = source
        self.report = report
        self.bindings = bindings
        self.receiver = receiver if receiver not in bindings.assigned else None
        self.overrides = set(overrides)
        self.assertions = []
        self.assignments = []

    def method(self, call):
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            return None
        owner = call.func.value
        if isinstance(owner, ast.Name) and owner.id == self.receiver and call.func.attr not in self.overrides:
            return call.func.attr
        return None

    def assertion(self, node):
        return isinstance(node, ast.Assert) or (
            "failureException" not in self.overrides
            and isinstance(node, ast.Expr) and self.method(node.value) in ASSERT_METHODS
        )

    def emit(self, rule_id, node, rationale, repair_hint, severity="blocking", end_line=None):
        self.report["findings"].append({
            "rule_id": rule_id, "severity": severity, "path": self.report["path"],
            "line": node.lineno, "end_line": end_line or node.end_lineno,
            "column": node.col_offset + 1,
            "rationale": rationale,
            "evidence": (ast.get_source_segment(self.source, node) or "").strip()[:240],
            "repair_hint": repair_hint,
        })

    def visit_Assert(self, node):
        self.assertions.append(node)
        try:
            passes = bool(literal(node.test))
        except (ValueError, TypeError, SyntaxError, OverflowError, RecursionError):
            passes = False
        if passes:
            self.emit("TS001", node, "This assertion's literal-only condition is always truthy when evaluated.",
                      "Assert the actual observable result against an independent expected value.")

    def visit_Expr(self, node):
        method = self.method(node.value)
        if method not in ASSERT_METHODS:
            self.generic_visit(node)
            return
        self.assertions.append(node)
        args = node.value.args
        try:
            if method in ("assertTrue", "assertFalse") and args:
                passes = bool(literal(args[0])) == (method == "assertTrue")
            elif method in UNIT_COMPARISONS and len(args) >= 2:
                passes = bool(UNIT_COMPARISONS[method](literal(args[0]), literal(args[1])))
            else:
                passes = False
        except (ValueError, TypeError, SyntaxError, OverflowError, RecursionError):
            passes = False
        if passes:
            self.emit("TS001", node, "This standard unittest assertion compares only passing literal values.",
                      "Assert the actual observable result against an independent expected value.")

    def catches_assertion(self, node):
        if node is None:
            return True
        if isinstance(node, ast.Tuple):
            values = [self.catches_assertion(item) for item in node.elts]
            return True if True in values and None not in values else (None if None in values else False)
        name = self.bindings.resolve(node)
        if name in {"builtins.AssertionError", "builtins.Exception", "builtins.BaseException"}:
            return True
        if name and name.startswith("builtins."):
            return False
        return None

    def visit_Try(self, node):
        if not node.orelse and not node.finalbody and any(self.assertion(item) for item in node.body):
            for handler in node.handlers:
                catches = self.catches_assertion(handler.type)
                if catches is None:
                    break
                if catches:
                    if inert(handler.body):
                        self.emit("TS002", node, "An empty handler catches AssertionError from a direct assertion in this try block.",
                                  "Remove the handler, re-raise, or express the intended exception contract with raises/assertRaises.")
                    break
        self.generic_visit(node)

    def visit_With(self, node):
        for item in node.items:
            call = item.context_expr
            if isinstance(call, ast.Call) and (
                self.bindings.resolve(call.func) == "pytest.raises" or
                self.method(call) in {"assertRaises", "assertRaisesRegex"}
            ):
                return
        self.generic_visit(node)

    visit_AsyncWith = visit_With

    def visit_Assign(self, node):
        self.assignments.append(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        pass

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef

    def mock_hints(self):
        for node in self.assignments:
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                continue
            name = node.targets[0].id
            if name not in TARGET_NAMES or not isinstance(node.value, ast.Call) or self.bindings.resolve(node.value.func) not in MOCKS:
                continue
            if self.bindings.writes.get(name) != 1:
                continue
            uses = [item for item in self.assertions if item.lineno > node.lineno
                    and any(isinstance(child, ast.Name) and child.id == name for child in ast.walk(item))]
            if uses:
                self.emit("TS003", node, f"The explicit target name '{name}' is bound to a unittest mock and referenced by a later assertion; semantic SUT identity is unproven.",
                          "Review whether the real target should run. Keep legitimate I/O boundary mocks and verify the real target's observable behavior.",
                          "review", max(item.end_lineno for item in uses))


def scan_source(source, path, changed_lines=None):
    report = {"path": path, "status": "checked", "sha256": hashlib.sha256(source).hexdigest(),
              "bytes": len(source), "test_functions": 0, "assertions_analyzed": 0, "findings": [], "errors": []}
    if len(source) > MAX_SOURCE_BYTES:
        report.update(status="error", errors=[{"code": "source_too_large", "message": "This preview supports source files up to 1 MiB."}])
        return report
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
        text = source.decode(encoding)
    except (UnicodeError, SyntaxError, LookupError) as error:
        report.update(status="error", errors=[{"code": "decode_error", "message": str(error)}])
        return report
    try:
        tree = ast.parse(text, filename=path)
    except (SyntaxError, ValueError, RecursionError) as error:
        report.update(status="error", errors=[{"code": "parse_error", "line": getattr(error, "lineno", None),
                                               "message": getattr(error, "msg", str(error))}])
        return report
    module = Bindings(tree.body)
    mutations = [item for item in ast.walk(tree) if isinstance(item, ast.Attribute)
                 and isinstance(item.ctx, (ast.Store, ast.Del))]
    standard_overrides = {item.attr for item in mutations if module.resolve(item.value) == "unittest.TestCase"}
    tests = []
    for node in tree.body:
        if isinstance(node, FUNCTIONS) and node.name.startswith("test_"):
            tests.append((node, None, ()))
        elif isinstance(node, ast.ClassDef):
            is_case = (len(node.bases) == 1 and not node.keywords and not node.decorator_list
                       and module.resolve(node.bases[0]) == "unittest.TestCase")
            if node.name.startswith("Test") or is_case:
                overrides = set(Bindings(node.body).names) | standard_overrides
                overrides |= {item.attr for item in mutations if isinstance(item.value, ast.Name) and item.value.id == node.name}
                for method in node.body:
                    if isinstance(method, FUNCTIONS) and method.name.startswith("test_"):
                        positional = [*method.args.posonlyargs, *method.args.args]
                        receiver = positional[0].arg if is_case and positional and not method.decorator_list else None
                        tests.append((method, receiver, overrides))
    report["test_functions"] = len(tests)
    if not tests:
        report.update(status="error", errors=[{"code": "no_supported_tests", "message": "No statically recognized test functions; dynamic/custom collection is unsupported."}])
    for function, receiver, overrides in tests:
        parameters = [item.arg for item in [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]]
        parameters += [item.arg for item in (function.args.vararg, function.args.kwarg) if item]
        bindings = Bindings(function.body, module, parameters)
        mutated = {item.attr for stmt in function.body for item in ast.walk(stmt)
                   if isinstance(item, ast.Attribute) and isinstance(item.ctx, (ast.Store, ast.Del))
                   and isinstance(item.value, ast.Name) and item.value.id == receiver}
        rules = Rules(text, report, bindings, receiver, set(overrides) | mutated)
        for stmt in function.body:
            rules.visit(stmt)
        rules.mock_hints()
        report["assertions_analyzed"] += len(rules.assertions)
    if changed_lines is not None:
        report["findings"] = [item for item in report["findings"]
                              if any(item["line"] <= line <= item["end_line"] for line in changed_lines)]
    report["findings"].sort(key=lambda item: (item["line"], item["column"], item["rule_id"]))
    return report
