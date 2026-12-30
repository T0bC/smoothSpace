#!/usr/bin/env python3
"""
check_tests.py -- static lint against fake Python tests (stdlib only, AST based)

What: scans every `test_*.py` under the given folders (default: test/) and fails when a test function
      - has no assertion (assert statement, pytest.raises, np.testing.assert_*, self.assert*),
      - asserts only constants (`assert True`, `assert 1`, `assert x or True`), or compares an expression with itself (`assert x == x`),
      - asserts only weak properties (isinstance / len / .shape / `is not None`) and never a value,
      - never calls a function of the project (a name imported from a non-stdlib, non-third-party module,
        e.g. `from smothe_dsp import band_centres`),
      - has an assertion that can never run (`if False:`, `while False:`, the else of `if True:`),
      - is skipped / xfailed (decorator or pytest.skip / pytest.xfail call),
      - swallows errors (bare `except:` or `except Exception` whose body is only pass / ...),
      - monkeypatches or mocks a name of the project module (the unit under test must run for real).
      A test file without any test function is an error too, and so is a module- or class-wide skip
      (`pytestmark = pytest.mark.skip / skipif / xfail`, pytest.skip() outside a function).
      A folder named on the command line must exist and hold test files.
Why:  TDD rule of this repo: test first, see it fail, then make it pass. A test that cannot fail proves nothing.
      This lint catches the obvious fakes; a test that passes the lint can still be weak, so reviews (and a
      deliberate break of the function: the test must go red) stay mandatory.

Usage (project root):
    python3 tools/check_tests.py [folder ...]        exit 1 with one line per problem, exit 0 + "TEST LINT OK"
"""

import ast
import sys
from pathlib import Path

THIRD_PARTY = {"numpy", "np", "scipy", "pytest", "soundfile", "matplotlib", "unittest", "hypothesis"}
STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}
WEAK_CALLS = {"isinstance", "len", "hasattr", "callable", "type"}
SKIP_NAMES = {"skip", "skipif", "xfail", "importorskip"}


def dotted(node):
    """'a.b.c' for Name / Attribute chains, else ''."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def project_names(tree):
    """Names bound by imports from project modules (not stdlib, not third party)."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if node.level or (root not in STDLIB and root not in THIRD_PARTY):
                if root:
                    names.add(root)          # module path, for "module.func" patch targets
                for a in node.names:
                    names.add(a.asname or a.name)
        elif isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                if root not in STDLIB and root not in THIRD_PARTY:
                    names.add(a.asname or root)
    return names


def is_const(node):
    """True for literals and containers made only of literals."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        return all(is_const(e) for e in node.elts)
    if isinstance(node, ast.UnaryOp):
        return is_const(node.operand)
    return False


def truthy(node):
    """Truth value of a constant expression (see is_const)."""
    if isinstance(node, ast.Constant):
        return bool(node.value)
    if isinstance(node, ast.UnaryOp):
        return truthy(node.operand) != isinstance(node.op, ast.Not)
    return bool(node.elts)


def is_always_true_or(node):
    """True if an `or` with a truthy constant operand sits in the boolean structure (and / or / not) of `node`."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return is_always_true_or(node.operand)
    if not isinstance(node, ast.BoolOp):
        return False
    if isinstance(node.op, ast.Or) and any(is_const(v) and truthy(v) for v in node.values):
        return True
    return any(is_always_true_or(v) for v in node.values)


def dead_nodes(fn):
    """ids of all nodes in blocks that a constant condition keeps from ever running."""
    dead = set()
    for node in ast.walk(fn):
        if isinstance(node, (ast.If, ast.While)) and is_const(node.test):
            if not truthy(node.test):
                block = node.body
            else:
                block = node.orelse if isinstance(node, ast.If) else []
            dead.update(id(n) for stmt in block for n in ast.walk(stmt))
    return dead


def is_assert_call(node):
    """True for calls that assert: assert*, np.testing.assert_*, pytest.raises / warns."""
    if not isinstance(node, ast.Call):
        return False
    name = dotted(node.func)
    last = name.split(".")[-1]
    return last.startswith("assert") or name.endswith("testing.assert_allclose") or last in ("raises", "warns")


def is_weak(test):
    """Assertion that only checks type / size / existence."""
    if isinstance(test, ast.Call) and dotted(test.func) in WEAK_CALLS:
        return True
    if isinstance(test, ast.Compare):
        sides = [test.left] + list(test.comparators)
        if all(isinstance(o, (ast.IsNot, ast.Is)) for o in test.ops) and any(
                isinstance(s, ast.Constant) and s.value is None for s in sides):
            return True
        def size_like(n):
            return (isinstance(n, ast.Attribute) and n.attr in ("shape", "ndim", "dtype", "size")) or (
                isinstance(n, ast.Call) and dotted(n.func) in WEAK_CALLS)
        if any(size_like(s) for s in sides):
            return True
    return False


def assertion_kinds(fn):
    """(strong_count, weak_count, problems) for one test function."""
    strong, weak, problems = 0, 0, []
    dead = dead_nodes(fn)
    for node in ast.walk(fn):
        if id(node) in dead:
            if isinstance(node, ast.Assert) or is_assert_call(node):
                problems.append("has an assertion that can never run (line %d)" % node.lineno)
        elif isinstance(node, ast.Assert):
            t = node.test
            if is_const(t) or is_always_true_or(t):
                problems.append("asserts a constant (line %d)" % node.lineno)
            elif isinstance(t, ast.Compare) and len(t.comparators) == 1 and ast.dump(t.left) == ast.dump(t.comparators[0]):
                problems.append("compares an expression with itself (line %d)" % node.lineno)
            elif is_weak(t):
                weak += 1
            else:
                strong += 1
        elif is_assert_call(node):
            strong += 1
    return strong, weak, problems


def calls_project(fn, pnames):
    """True if the test calls something bound from a project module (directly or as module.attr)."""
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            name = dotted(node.func)
            if name and name.split(".")[0] in pnames:
                return True
    return False


def check_fn(fn, pnames, helpers):
    """Problems of one test function. helpers = module-level non-test functions (fixtures / helpers count as calls
    into the project only if they themselves call it)."""
    probs = []
    for d in fn.decorator_list:
        target = d.func if isinstance(d, ast.Call) else d
        if dotted(target).split(".")[-1] in SKIP_NAMES:
            probs.append("is skipped / xfailed by a decorator")
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            name = dotted(node.func)
            if name.split(".")[-1] in SKIP_NAMES and name.split(".")[0] == "pytest":
                probs.append("calls %s (line %d)" % (name, node.lineno))
            if name.endswith("setattr") and node.args:
                tgt = node.args[0]
                tname = dotted(tgt) if not isinstance(tgt, ast.Constant) else str(tgt.value)
                if tname.split(".")[0] in pnames:
                    probs.append("monkeypatches the project (%s, line %d)" % (tname, node.lineno))
            if name.split(".")[-1] == "patch" and node.args and isinstance(node.args[0], ast.Constant):
                if str(node.args[0].value).split(".")[0] in pnames:
                    probs.append("mocks the project (%s, line %d)" % (node.args[0].value, node.lineno))
        if isinstance(node, ast.ExceptHandler):
            broad = node.type is None or dotted(node.type) in ("Exception", "BaseException")
            empty = all(isinstance(s, ast.Pass) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
                        for s in node.body)
            if broad and empty:
                probs.append("swallows exceptions (line %d)" % node.lineno)
    strong, weak, aprobs = assertion_kinds(fn)
    probs += aprobs
    if strong == 0 and weak == 0 and not aprobs:
        # assertions may live in a module helper called by the test
        called = {dotted(n.func) for n in ast.walk(fn) if isinstance(n, ast.Call)}
        if not any(c in helpers and assertion_kinds(helpers[c])[0] for c in called):
            probs.append("has no assertion")
    elif strong == 0 and weak:
        probs.append("checks only type / size / None, never a value")
    direct = calls_project(fn, pnames)
    via_helper = any(dotted(n.func) in helpers and calls_project(helpers[dotted(n.func)], pnames)
                     for n in ast.walk(fn) if isinstance(n, ast.Call))
    via_fixture = any(a.arg in helpers and calls_project(helpers[a.arg], pnames) for a in fn.args.args)
    if not (direct or via_helper or via_fixture):
        probs.append("never calls a project function (imported project names: %s)" %
                     (", ".join(sorted(pnames)) or "none"))
    return probs


def module_skips(tree):
    """(line, problem) for skips that switch off a whole module or class."""
    out = []
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    for scope in scopes:
        for node in scope.body:
            targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and "pytestmark" in map(dotted, targets):
                marks = node.value.elts if isinstance(node.value, (ast.List, ast.Tuple)) else [node.value]
                for m in marks:
                    name = dotted(m.func if isinstance(m, ast.Call) else m)
                    if name.split(".")[-1] in SKIP_NAMES:
                        out.append((node.lineno, "pytestmark = %s switches tests off" % name))
    todo = list(tree.body)          # everything that runs on import, so not the function bodies
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Call) and dotted(node.func) == "pytest.skip":
            out.append((node.lineno, "calls pytest.skip outside a function"))
        todo.extend(ast.iter_child_nodes(node))
    return out


def check_file(path):
    """List of 'file:line name: problem' strings."""
    tree = ast.parse(path.read_text(), str(path))
    pnames = project_names(tree)
    helpers = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("test")}
    tests = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("test")]
    out = ["%s:%d %s" % (path, line, p) for line, p in module_skips(tree)]
    if not tests:
        return out + ["%s: no test functions" % path]
    for fn in tests:
        for p in check_fn(fn, pnames, helpers):
            out.append("%s:%d %s: %s" % (path, fn.lineno, fn.name, p))
    return out


def main(argv, root=Path(__file__).resolve().parent.parent):
    """Lint the named folders (default: <root>/test); print the problems and return the exit code."""
    for a in argv:
        if not Path(a).is_dir():
            print("TEST LINT FAILED: no such folder " + a)
            return 1
        if not any(Path(a).rglob("test_*.py")):
            print("TEST LINT FAILED: no test_*.py files under " + a)
            return 1
    folders = [Path(a) for a in argv] or [root / "test"]
    files = sorted({f for d in folders for f in Path(d).rglob("test_*.py")})
    if not files:
        print("TEST LINT: no test_*.py files under " + ", ".join(map(str, folders)))
        return 0
    problems = [p for f in files for p in check_file(f)]
    for p in problems:
        print(p)
    if problems:
        print("TEST LINT FAILED: %d problem(s) in %d file(s)" % (len(problems), len(files)))
        return 1
    print("TEST LINT OK (%d files)" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
