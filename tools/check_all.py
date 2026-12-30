#!/usr/bin/env python3
"""
check_all.py -- every check of the project with one command

What: runs tools/run_tests.py (JS unit tests + golden), tools/check_tests.py (fake-test lint), `tools/amxd.py lint`,
      `tools/amxd.py check` and pytest over test/. Every check runs even when an earlier one failed; each gets one
      line (name, OK / FAILED, seconds), failed ones also their output; the last line is RESULT.
Why:  one command before handing work over, so no check is forgotten.

pytest: test/ is split by subfolder (files directly in test/ form one more group) and the groups run as parallel
processes. The folders are found by looking for test files, so a new one is never missed. A group that collects
nothing (exit code 5) is a failure. The interpreter is the current one if it can import pytest, else the python of
the conda env named in environment.yml; without either the pytest check FAILS.
The other checks run one after another before pytest (`amxd.py check` writes the sync record .amxd_state.json).

Usage (project root):
    python3 tools/check_all.py            all checks, exit 1 if any failed
    python3 tools/check_all.py --quick    without pytest
"""

import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = [("run_tests", ["run_tests.py"]), ("check_tests", ["check_tests.py"]),
          ("amxd lint", ["amxd.py", "lint"]), ("amxd check", ["amxd.py", "check"])]
AUTO = object()                      # main(python=...) default: look for an interpreter with pytest


def conda_roots():
    """Folders that may be a conda installation, most specific first."""
    roots = []
    prefixes = [os.environ.get("CONDA_PREFIX"), sys.prefix, sys.base_prefix]
    for prefix in filter(None, prefixes):
        p = Path(prefix)
        roots.append(p.parent.parent if p.parent.name == "envs" else p)
    for exe in filter(None, [os.environ.get("CONDA_EXE"), shutil.which("conda")]):
        roots.append(Path(exe).parent.parent)
    for base in (Path.home(), Path("/opt"), Path("/opt/homebrew")):
        roots += [base / n for n in ("miniconda3", "anaconda3", "miniforge3", "mambaforge")]
    return list(dict.fromkeys(roots))


def env_name(root):
    """The env name in environment.yml, None without one."""
    try:
        m = re.search(r"^name:\s*(\S+)", (root / "environment.yml").read_text(), re.M)
    except OSError:
        return None
    return m.group(1) if m else None


def has_pytest(python):
    """True if the interpreter runs and can import pytest."""
    try:
        return subprocess.run([python, "-c", "import pytest"], capture_output=True).returncode == 0
    except OSError:
        return False


def find_python(root, current=sys.executable, roots=None):
    """An interpreter with pytest: `current`, else the env of environment.yml under one of `roots`; else None."""
    if has_pytest(current):
        return current
    name = env_name(root)
    for base in (conda_roots() if roots is None else roots) if name else []:
        python = str(Path(base) / "envs" / name / "bin" / "python")
        if has_pytest(python):
            return python
    return None


def test_groups(root):
    """{group: [test files]}: one group per subfolder of test/, "test" for the files directly in it."""
    groups = {}
    test_dir = root / "test"
    for f in sorted(set(test_dir.rglob("test_*.py")) | set(test_dir.rglob("*_test.py"))):
        parts = f.relative_to(test_dir).parts
        group = "test/" + parts[0] if len(parts) > 1 else "test"
        groups.setdefault(group, []).append(f.relative_to(root).as_posix())
    return groups


def run_command(cmd, root):
    """Run a command in the project; returns (exit code, stdout and stderr merged)."""
    p = subprocess.run(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return p.returncode, p.stdout


def run_pytest(root, python):
    """All test groups in parallel; returns (ok, note for the status line, output of the failed groups)."""
    if python is AUTO:
        python = find_python(root)
    if python is None:
        name = env_name(root) or "<env>"
        return False, "not run", ("no interpreter with pytest found. Create the env (conda env create -f "
                                  "environment.yml), then: conda run -n %s python tools/check_all.py" % name)
    groups = test_groups(root)
    if not groups:
        return False, "0 passed", "no test_*.py file found under test/"
    # no cacheprovider: the processes would write the same .pytest_cache
    cmd = [python, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    with ThreadPoolExecutor(len(groups)) as pool:
        runs = list(pool.map(lambda files: run_command(cmd + files, root), groups.values()))
    passed, failed = 0, []
    for group, (code, out) in zip(groups, runs):
        counts = re.findall(r"(\d+) passed", out)
        passed += int(counts[-1]) if counts else 0
        if code:
            failed.append("--- %s (pytest exit code %d)\n%s" % (group, code, out.rstrip()))
    return not failed, "%d passed" % passed, "\n".join(failed)


def report(name, ok, seconds, note="", output=""):
    """One status line, followed by the output of a failed check."""
    print("%-12s %-6s %6.1f s%s" % (name, "OK" if ok else "FAILED", seconds, "  " + note if note else ""))
    if not ok and output.strip():
        print(output.rstrip())
    sys.stdout.flush()


def main(argv=None, root=ROOT, python=AUTO):
    """Run all checks for the project at `root`; print RESULT and return the exit code."""
    quick = "--quick" in (sys.argv[1:] if argv is None else argv)
    failed = []
    for name, (script, *args) in CHECKS:
        start = time.monotonic()
        code, out = run_command([sys.executable, str(root / "tools" / script), *args], root)
        report(name, code == 0, time.monotonic() - start, output=out)
        if code:
            failed.append(name)
    if not quick:
        start = time.monotonic()
        ok, note, out = run_pytest(root, python)
        report("pytest", ok, time.monotonic() - start, note, out)
        if not ok:
            failed.append("pytest")
    result = "FAILED (%s)" % ", ".join(failed) if failed else "OK"
    print("RESULT: %s%s" % (result, " (--quick: pytest skipped)" if quick else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
