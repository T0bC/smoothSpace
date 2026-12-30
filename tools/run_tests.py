#!/usr/bin/env python3
"""
run_tests.py -- one-command test run for the device's v8ui JavaScript, driven by project.json

What: runs every unit test listed in project.json "tests" under macOS `jsc` (JavaScriptCore) and, if
      project.json has a "regression" block, the golden-snapshot regression: the entry JS is driven through
      scripted scenarios with the mocks in test/, the recorded drawing commands / Console lines are compared
      with the golden file, once per require() resolution mode (must give identical output). A last run with
      a resolver that finds nothing checks the loader-failure handling (no exception, one error line per module).
Why:  refactors must not change the picture unintentionally. Identical command streams = identical picture.

project.json:
    "console_prefix": "<name>"                      prefix of the entry JS's Console lines
    "tests": [{"file": "test/x_test.js", "ok": "X TEST OK", "preload": ["test/mocks.js"]}]
                    run as `jsc [preload...] file -- <project root>`; pass = exit 0 + the ok marker in stdout
                    ("preload" is optional)
    "regression": {"script": "test/regression.js", "golden": "test/golden/regression.json",
                   "modes": ["dot", "bare"], "loader_modules": N, "preload": [...]}
                    run as `jsc <preload> script -- <project root> <mode>`; the script prints
                    "@@RESULT@@" + JSON ({"results": {...}, "loader": [...]}; mode "none" -> {"loaderFail": {...}}).
                    default preload = test/mocks.js (+ test/fixtures.js if it exists).
                    N = number of modules the entry JS loads (0 = no loader check).

Usage (project root):
    python3 tools/run_tests.py            unit tests + compare with golden, exit 1 on any difference
    python3 tools/run_tests.py --update   rewrite the golden file (ONLY for intended visual changes!)
--update runs the unit tests first, then prints what differs from the old golden file (per scenario: frame numbers,
changed texts and Console lines) and writes the new one; without differences the file is left untouched.
Also a failure (exit 1):
    a "regression" block without its golden file (run --update on known-good code first);
    --update while any scenario reports an error or a unit test fails (the golden file is left as it is);
    a test/**/*_test.js that "tests" does not list.
"""

import json
import subprocess
import sys
import textwrap
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JSC_CANDIDATES = [
    "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc",
    "/System/Library/Frameworks/JavaScriptCore.framework/Helpers/jsc",
    "/usr/local/bin/jsc",
]
MARK = "@@RESULT@@"


def find_jsc():
    """Return the path of the jsc binary or exit with a message."""
    for c in JSC_CANDIDATES:
        if Path(c).exists():
            return c
    sys.exit("jsc (JavaScriptCore shell) not found; looked in: " + ", ".join(JSC_CANDIDATES))


def default_preload(root):
    """Mock files every regression run loads first: test/mocks.js and, if present, test/fixtures.js."""
    return [f for f in ("test/mocks.js", "test/fixtures.js") if (root / f).exists()]


def run_mode(reg, mode, root):
    """Run the regression script under jsc for one require mode; return the parsed results dict."""
    preload = reg.get("preload", default_preload(root))
    cmd = [find_jsc(), *preload, reg["script"], "--", str(root), mode]
    p = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if p.returncode != 0 or MARK not in p.stdout:
        sys.exit("jsc failed (mode %s):\n%s\n%s" % (mode, p.stdout[-2000:], p.stderr[-2000:]))
    return json.loads(p.stdout.split(MARK, 1)[1])


def changes(old, new):
    """What differs between two lists of strings: "-'gone' +'added'", or "order changed"."""
    old_n, new_n = Counter(old), Counter(new)
    parts = ["-" + repr(t) for t in (old_n - new_n).elements()] + ["+" + repr(t) for t in (new_n - old_n).elements()]
    return " ".join(parts) or "order changed"


def differing(old, new):
    """Indices at which two lists differ, including those only one of them has."""
    return [i for i in range(max(len(old), len(new))) if old[i:i + 1] != new[i:i + 1]]


def scenario_diff(g, n):
    """Difference descriptions of one scenario present on both sides."""
    why = []
    for key in sorted((set(g) | set(n)) - {"frames", "texts"}):
        a, b = g.get(key), n.get(key)
        if a == b:
            continue
        if isinstance(a, list) or isinstance(b, list):
            why.append("%s: %s" % (key, changes([str(x) for x in a or []], [str(x) for x in b or []])))
        else:
            why.append("%s %s -> %s" % (key, a, b))
    gf, nf = g.get("frames", []), n.get("frames", [])
    if len(gf) != len(nf):
        why.append("frame count %d -> %d" % (len(gf), len(nf)))
    names = []
    for i in differing(gf, nf):
        a, b = gf[i:i + 1], nf[i:i + 1]
        counts = a and b and a[0].get("n") != b[0].get("n")
        names.append("%d (commands %s -> %s)" % (i, a[0].get("n"), b[0].get("n")) if counts else str(i))
    if names:
        why.append("frames differ: " + ", ".join(names))
    gt, nt = g.get("texts", []), n.get("texts", [])
    by_change = {}                                   # the same change in several frames is reported once
    for i in differing(gt, nt):
        what = changes(gt[i] if i < len(gt) else [], nt[i] if i < len(nt) else [])
        by_change.setdefault(what, []).append(str(i))
    why += ["texts in frames %s: %s" % (", ".join(frames), what) for what, frames in by_change.items()]
    return why


def diff(golden, new):
    """Compare two result dicts. Returns one entry per differing scenario (may hold several short lines)."""
    out = []
    for name in sorted(set(golden) | set(new)):
        g, n = golden.get(name), new.get(name)
        if g is None or n is None:
            out.append("%s: %s" % (name, "missing in new run" if n is None else "not in golden"))
        elif g != n:
            if "error" in n:
                out.append("%s: ERROR %s" % (name, n["error"]))
                continue
            lines = []
            for why in scenario_diff(g, n) or ["differs"]:
                lines += textwrap.wrap("%s: %s" % (name, why), 96, subsequent_indent="      ")
            out.append("\n   ".join(lines))
    return out


def write_golden(golden_path, results, root):
    """--update: print how `results` differ from the old golden file and write it, unless nothing differs."""
    name = golden_path.relative_to(root).as_posix()
    errors = ["%s: ERROR %s" % (s, v["error"]) for s, v in sorted(results.items()) if "error" in v]
    if errors:
        for line in errors:
            print("   " + line)
        print("golden NOT written: %d scenario(s) failed" % len(errors))
        return len(errors)
    old = None
    if golden_path.exists():
        try:
            old = json.loads(golden_path.read_text())
        except ValueError:
            print("old golden file is not readable JSON, so there is nothing to compare with")
    if old is not None:
        d = diff(old, results)
        if not d:
            print("no differences; golden left untouched: %s" % name)
            return 0
        for line in d:
            print("   " + line)
        print("%d scenario(s) differ from the old golden" % len(d))
    new_file = not golden_path.exists()
    golden_path.parent.mkdir(parents=True, exist_ok=True)
    golden_path.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n")
    print("golden %s: %s" % ("written (new file)" if new_file else "rewritten", name))
    return 0


def summarize(results):
    """One-line statistics proving the golden data is not trivial."""
    ok = [v for v in results.values() if "error" not in v]
    return "%d scenarios, %d frames, strokes %d, blits %d, max distinct colors %d, errors %d" % (
        len(results), sum(len(v.get("frames", [])) for v in ok), sum(v.get("strokes", 0) for v in ok),
        sum(v.get("blits", 0) for v in ok), max([v.get("colors", 0) for v in ok] or [0]), len(results) - len(ok))


def run_unit(test, root):
    """Run one unit test; returns True if jsc exits 0 and prints the ok marker."""
    f = test["file"]
    if not (root / f).exists():
        print("%s: FAILED (file not found)" % f)
        return False
    cmd = [find_jsc(), *test.get("preload", []), f, "--", str(root)]
    p = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    ok = p.returncode == 0 and test["ok"] in p.stdout
    print("%s: %s" % (f, p.stdout.strip() if ok else "FAILED\n" + p.stdout[-1500:] + p.stderr[-1500:]))
    return ok


def unlisted_tests(tests, root):
    """Print one FAILED line per test/**/*_test.js that project.json does not list; returns their number."""
    listed = {Path(t["file"]).as_posix() for t in tests}
    found = {f.relative_to(root).as_posix() for f in (root / "test").rglob("*_test.js")}
    for f in sorted(found - listed):
        print("%s: FAILED (not listed in project.json \"tests\", so it never runs)" % f)
    return len(found - listed)


def run_regression(reg, update, root, prefix):
    """Golden comparison for every mode + loader-failure check. Returns the number of problems."""
    golden_path = root / reg["golden"]
    # expected module-loader Console line per require mode
    expect_loader = {"dot": prefix + ": modules loaded via ./sub/name", "bare": prefix + ": modules loaded via bare name"}
    error_line = prefix + ": could not load module"
    modes = reg.get("modes", ["dot", "bare"])
    run0 = run_mode(reg, modes[0], root)
    first = run0["results"]
    print("run (%s): %s" % (modes[0], summarize(first)))
    if update:
        return write_golden(golden_path, first, root)
    if not golden_path.exists():
        print("regression: no golden file %s; run `python3 tools/run_tests.py --update` on known-good code first"
              % golden_path.relative_to(root))
        return 1
    golden = json.loads(golden_path.read_text())
    bad = 0
    for mode in modes:
        run = run0 if mode == modes[0] else run_mode(reg, mode, root)
        res = run["results"]
        d = diff(golden, res)
        print("mode %-4s: %d scenarios, %d differences; loader line: %s" % (mode, len(res), len(d), run.get("loader") or "(none)"))
        if run.get("loader") and mode in expect_loader and run["loader"] != [expect_loader[mode]]:
            print("   LOADER LINE MISMATCH, expected %s" % expect_loader[mode])
            bad += 1
        for line in d[:20]:
            print("   " + line)
        bad += len(d)
    # loader failure: nothing resolves -> no exception, one error line per module, no success line
    n_mod = reg.get("loader_modules", 0)
    if n_mod:
        lf = run_mode(reg, "none", root)["loaderFail"]
        errs = [p for p in lf.get("posts", []) if p.startswith(error_line)]
        ok = lf.get("error") is None and len(errs) == n_mod and not any("modules loaded via" in p for p in lf.get("posts", []))
        print("mode none: loader failure handling %s (%d '%s' lines, error=%s)" % ("ok" if ok else "FAILED", len(errs), error_line, lf.get("error")))
        if not ok:
            bad += 1
    else:
        print("mode none: loader failure check skipped (loader_modules = 0)")
    return bad


def main(argv=None, root=ROOT):
    """Run unit tests, then the regression for the project at `root`; print RESULT and return the exit code."""
    update = "--update" in (sys.argv[1:] if argv is None else argv)
    project = json.loads((root / "project.json").read_text())
    reg = project.get("regression")
    bad = unlisted_tests(project.get("tests", []), root)
    for test in project.get("tests", []):
        if not run_unit(test, root):
            bad += 1
    if update and bad:
        print("golden NOT written: %d unit test problem(s)" % bad)
        return 1
    if reg:
        bad += run_regression(reg, update, root, project.get("console_prefix", project["name"]))
    elif update:
        print("no \"regression\" block in project.json; nothing to update")
    if update:
        return 1 if bad else 0
    print("RESULT: %s" % ("OK, 0 diffs vs golden" if not bad else "FAILED, %d problem(s)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
