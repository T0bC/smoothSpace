"""
Tests of tools/check_tests.py: the fake-test patterns the lint must report, and look-alikes it must leave alone.

Each test writes a small test file into tmp_path and lints it with check_file / main. The sample files use a
made-up module `myproj` as the project under test (they are parsed, never run).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from check_tests import check_file, main  # noqa: E402

HEAD = "import pytest\nfrom myproj import f\n\n"
GOOD = "def test_f():\n    assert f(1) == 2\n"


def lint(tmp_path, body):
    """Problems of a sample test file with the standard imports followed by `body`."""
    path = tmp_path / "test_sample.py"
    path.write_text(HEAD + body)
    return check_file(path)


@pytest.mark.parametrize("body", [
    "pytestmark = pytest.mark.skip\n" + GOOD,
    "pytestmark = pytest.mark.skip(reason='later')\n" + GOOD,
    "pytestmark = pytest.mark.skipif(True, reason='x')\n" + GOOD,
    "pytestmark: object = pytest.mark.xfail\n" + GOOD,
    "pytestmark = [pytest.mark.slow, pytest.mark.skip]\n" + GOOD,
    "pytestmark = (pytest.mark.xfail(strict=False),)\n" + GOOD,
    "class TestF:\n    pytestmark = pytest.mark.skip\n\n    def test_f(self):\n        assert f(1) == 2\n",
    "pytest.skip('later', allow_module_level=True)\n" + GOOD,
    "if f:\n    pytest.skip('later', allow_module_level=True)\n" + GOOD,
])
def test_a_module_or_class_wide_skip_is_reported(tmp_path, body):
    problems = lint(tmp_path, body)
    assert len(problems) == 1
    assert "skip" in problems[0] or "xfail" in problems[0]


@pytest.mark.parametrize("body", [
    "pytestmark = pytest.mark.slow\n" + GOOD,
    "pytestmark = [pytest.mark.filterwarnings('error')]\n" + GOOD,
])
def test_other_module_marks_stay_clean(tmp_path, body):
    assert lint(tmp_path, body) == []


@pytest.mark.parametrize("expr", [
    "f(1) or True",
    "True or f(1) == 2",
    "f(1) == 2 or 'message'",
    "f(1) or f(2) or 1",
    "f(1) and (f(2) or True)",
    "not (f(1) or [0])",
])
def test_an_or_with_a_truthy_constant_is_a_constant_assert(tmp_path, expr):
    problems = lint(tmp_path, "def test_f():\n    assert %s\n" % expr)
    assert len(problems) == 1
    assert "asserts a constant (line 5)" in problems[0]


@pytest.mark.parametrize("expr", [
    "f(1) or f(2)",
    "f(1) == 2 or f(1) == 3",
    "f(1) == 2 or False",
    "f(1) == (f(2) or 1)",
    "f(1 or 2) == 2",
    "f(1) == 2 and True",
])
def test_a_real_or_expression_stays_clean(tmp_path, expr):
    assert lint(tmp_path, "def test_f():\n    assert %s\n" % expr) == []


@pytest.mark.parametrize("block", [
    "    if False:\n        assert f(1) == 2\n",
    "    if 0:\n        assert f(1) == 2\n",
    "    while False:\n        assert f(1) == 2\n",
    "    if True:\n        f(1)\n    else:\n        assert f(1) == 2\n",
    "    if False:\n        for x in f(1):\n            assert x == 2\n",
    "    f(1)\n    if False:\n        with pytest.raises(ValueError):\n            f(2)\n",
])
def test_an_assertion_that_can_never_run_is_reported_and_does_not_count(tmp_path, block):
    problems = lint(tmp_path, "def test_f():\n" + block)
    assert len(problems) == 1
    assert "can never run" in problems[0]


@pytest.mark.parametrize("block", [
    "    if f(0):\n        assert f(1) == 2\n",
    "    if True:\n        assert f(1) == 2\n",
    "    if False:\n        pass\n    else:\n        assert f(1) == 2\n",
    "    while False:\n        pass\n    else:\n        assert f(1) == 2\n",
    "    while f(0):\n        assert f(1) == 2\n",
])
def test_an_assertion_that_can_run_stays_clean(tmp_path, block):
    assert lint(tmp_path, "def test_f():\n" + block) == []


def test_a_helper_whose_assertion_never_runs_gives_no_assertion(tmp_path):
    problems = lint(tmp_path, "def check():\n    if False:\n        assert f(1) == 2\n\n\ndef test_f():\n    check()\n    f(1)\n")
    assert len(problems) == 1
    assert "has no assertion" in problems[0]


def test_a_named_folder_that_does_not_exist_fails(tmp_path, capsys):
    assert main([str(tmp_path / "nowhere")]) == 1
    out = capsys.readouterr().out
    assert "nowhere" in out and "no such folder" in out


def test_a_named_folder_without_test_files_fails_even_next_to_a_good_one(tmp_path, capsys):
    (tmp_path / "good").mkdir()
    (tmp_path / "good" / "test_a.py").write_text(HEAD + GOOD)
    (tmp_path / "empty").mkdir()
    assert main([str(tmp_path / "good"), str(tmp_path / "empty")]) == 1
    assert "no test_*.py files under %s" % (tmp_path / "empty") in capsys.readouterr().out
    assert main([str(tmp_path / "good")]) == 0
    assert "TEST LINT OK (1 files)" in capsys.readouterr().out


def test_the_default_run_without_python_tests_passes(tmp_path, capsys):
    assert main([], root=tmp_path) == 0
    assert "no test_*.py files" in capsys.readouterr().out
