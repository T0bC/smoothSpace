"""
Tests of tools/check_all.py: every check runs, failures are reported, no test folder or missing pytest goes unnoticed.

Each test builds a tiny project in tmp_path (stub tools that print their arguments, small real pytest files), so the
real suite is never run from inside itself.
"""
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import check_all  # noqa: E402

PASSING = "def test_a():\n    assert int('1') == 1\n"
FAILING = "def test_b():\n    assert int('1') == 2, 'MARKER_FAIL'\n"


def stub(code=0):
    """A stand-in tool script: prints its name and arguments, exits with `code`."""
    return "import sys\nfrom pathlib import Path\nprint('STUB', Path(sys.argv[0]).name, *sys.argv[1:])\nsys.exit(%d)\n" % code


def make_project(root, extra=None):
    """Write a mini project with passing stub tools and one passing test; `extra` = {path: text} overrides."""
    files = {"tools/run_tests.py": stub(), "tools/check_tests.py": stub(), "tools/amxd.py": stub(),
             "environment.yml": "name: mini-env\n", "test/gen/test_one.py": PASSING}
    files.update(extra or {})
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def run(root, capsys, *argv, **kwargs):
    """Run check_all on the mini project; returns (exit code, printed text)."""
    code = check_all.main(list(argv), root=root, **kwargs)
    return code, capsys.readouterr().out


def lines_of(out, name):
    """The status lines of check `name`."""
    return [l for l in out.splitlines() if l.startswith(name + " ") and (" OK " in l or " FAILED " in l)]


NAMES = ["run_tests", "check_tests", "amxd lint", "amxd check", "pytest"]


def test_all_checks_pass(tmp_path, capsys):
    make_project(tmp_path)
    code, out = run(tmp_path, capsys)
    assert code == 0
    for name in NAMES:
        assert len(lines_of(out, name)) == 1 and " OK " in lines_of(out, name)[0]
    assert "1 passed" in lines_of(out, "pytest")[0]
    assert out.strip().splitlines()[-1] == "RESULT: OK"
    assert "STUB" not in out                      # output of passing checks is not shown


def test_a_failing_check_does_not_stop_the_others_and_shows_its_output(tmp_path, capsys):
    make_project(tmp_path, {"tools/run_tests.py": stub(1), "tools/amxd.py": stub(1)})
    code, out = run(tmp_path, capsys)
    assert code == 1
    assert "STUB amxd.py lint" in out and "STUB amxd.py check" in out and "STUB run_tests.py" in out
    assert " OK " in lines_of(out, "check_tests")[0] and " OK " in lines_of(out, "pytest")[0]
    assert out.strip().splitlines()[-1] == "RESULT: FAILED (run_tests, amxd lint, amxd check)"


def test_tests_of_every_folder_and_of_test_itself_are_run(tmp_path, capsys):
    make_project(tmp_path, {"test/test_top.py": PASSING, "test/newfolder/deeper/test_new.py": PASSING})
    code, out = run(tmp_path, capsys)
    assert code == 0
    assert "3 passed" in lines_of(out, "pytest")[0]


def test_a_failing_test_fails_pytest_and_shows_its_output(tmp_path, capsys):
    make_project(tmp_path, {"test/sim/test_bad.py": FAILING})
    code, out = run(tmp_path, capsys)
    assert code == 1
    assert "MARKER_FAIL" in out and "test/sim" in out
    assert "FAILED" in lines_of(out, "pytest")[0] and "1 passed" in lines_of(out, "pytest")[0]


def test_a_folder_that_collects_nothing_is_a_failure(tmp_path, capsys):
    make_project(tmp_path, {"test/sim/test_empty.py": "x = 1\n"})
    code, out = run(tmp_path, capsys)
    assert code == 1
    assert "FAILED" in lines_of(out, "pytest")[0]
    assert "exit code 5" in out


def test_no_test_file_at_all_is_a_failure(tmp_path, capsys):
    make_project(tmp_path)
    (tmp_path / "test/gen/test_one.py").unlink()
    code, out = run(tmp_path, capsys)
    assert code == 1
    assert "FAILED" in lines_of(out, "pytest")[0] and "no test_*.py" in out


def test_quick_skips_pytest_and_says_so(tmp_path, capsys):
    make_project(tmp_path, {"test/gen/test_one.py": FAILING})
    code, out = run(tmp_path, capsys, "--quick")
    assert code == 0
    assert not lines_of(out, "pytest")
    assert out.strip().splitlines()[-1] == "RESULT: OK (--quick: pytest skipped)"


def test_missing_pytest_is_a_failure_that_says_how_to_run(tmp_path, capsys):
    make_project(tmp_path)
    code, out = run(tmp_path, capsys, python=None)
    assert code == 1
    assert "FAILED" in lines_of(out, "pytest")[0]
    assert "conda env create -f environment.yml" in out and "mini-env" in out


def fake_python(path, body):
    """An executable shell script standing in for a Python interpreter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body + "\n")
    os.chmod(path, path.stat().st_mode | stat.S_IXUSR)
    return str(path)


@pytest.mark.parametrize("current_exit, env_exit, expected", [(0, 0, "current"), (1, 0, "env"), (1, 1, None)])
def test_find_python_prefers_the_current_one_then_the_env_of_environment_yml(tmp_path, current_exit, env_exit, expected):
    fakes = {"current": fake_python(tmp_path / "current", "exit %d" % current_exit),
             "env": fake_python(tmp_path / "conda/envs/mini-env/bin/python", "exit %d" % env_exit)}
    make_project(tmp_path)
    found = check_all.find_python(tmp_path, current=fakes["current"], roots=[tmp_path / "none", tmp_path / "conda"])
    assert found == fakes.get(expected)


def test_conda_roots_include_the_root_above_an_active_env(monkeypatch, tmp_path):
    monkeypatch.setenv("CONDA_PREFIX", str(tmp_path / "conda/envs/other"))
    assert tmp_path / "conda" in check_all.conda_roots()
