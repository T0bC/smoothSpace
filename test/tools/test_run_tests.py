"""
Tests of tools/run_tests.py: when the device test run must report a failure.

Each test builds a tiny project in tmp_path (project.json, a regression script that prints the result marker, small
unit tests) and runs it with the real jsc.
"""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import run_tests  # noqa: E402

GOLDEN = "test/golden/regression.json"
SCENARIO = {"frames": [], "strokes": 1, "blits": 0, "colors": 1}


def make_project(root, results=None, extra=None):
    """Write a mini project whose regression script reports `results`; `extra` = {path: text} of further files."""
    results = {"one": SCENARIO} if results is None else results
    project = {"name": "mini", "tests": [{"file": "test/a_test.js", "ok": "A TEST OK"}],
               "regression": {"script": "test/regression.js", "golden": GOLDEN, "modes": ["dot"]}}
    files = {"project.json": json.dumps(project), "test/a_test.js": 'print("A TEST OK");\n',
             "test/regression.js": 'print("@@RESULT@@" + JSON.stringify(%s));\n' % json.dumps({"results": results, "loader": []})}
    files.update(extra or {})
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def run(root, capsys, *argv):
    """Run the tool on the mini project; returns (exit code, printed text)."""
    code = run_tests.main(list(argv), root=root)
    return code, capsys.readouterr().out


def test_update_writes_the_golden_file_and_the_next_run_passes(tmp_path, capsys):
    make_project(tmp_path)
    code, _ = run(tmp_path, capsys, "--update")
    assert code == 0
    assert json.loads((tmp_path / GOLDEN).read_text()) == {"one": SCENARIO}
    code, out = run(tmp_path, capsys)
    assert code == 0
    assert "A TEST OK" in out and "RESULT: OK" in out


def test_a_missing_golden_file_fails_the_run(tmp_path, capsys):
    make_project(tmp_path)
    code, out = run(tmp_path, capsys)
    assert code == 1
    assert "RESULT: FAILED, 1 problem" in out
    assert "--update" in out and "known-good" in out
    assert not (tmp_path / GOLDEN).exists()


@pytest.mark.parametrize("old", [None, "old golden\n"])
def test_update_with_a_failing_scenario_leaves_the_golden_file_alone(tmp_path, capsys, old):
    extra = {GOLDEN: old} if old else {}
    make_project(tmp_path, results={"one": SCENARIO, "broken": {"error": "TypeError: boom"}}, extra=extra)
    code, out = run(tmp_path, capsys, "--update")
    assert code == 1
    assert "broken: ERROR TypeError: boom" in out
    assert ((tmp_path / GOLDEN).read_text() if (tmp_path / GOLDEN).exists() else None) == old


@pytest.mark.parametrize("name", ["test/b_test.js", "test/sub/c_test.js"])
def test_a_unit_test_file_missing_from_project_json_fails_the_run(tmp_path, capsys, name):
    make_project(tmp_path, extra={name: 'print("never run");\n', GOLDEN: json.dumps({"one": SCENARIO})})
    code, out = run(tmp_path, capsys)
    assert code == 1
    assert [l for l in out.splitlines() if "FAILED" in l and name in l]
    assert "RESULT: FAILED, 1 problem" in out


def test_other_js_files_in_the_test_folder_need_no_entry(tmp_path, capsys):
    make_project(tmp_path, extra={"test/mocks.js": "var x = 1;\n", GOLDEN: json.dumps({"one": SCENARIO})})
    code, out = run(tmp_path, capsys)
    assert code == 0
    assert "RESULT: OK" in out


def scenario(frames=(("aa", 5),), texts=(("20 Hz",),), strokes=1):
    """A result entry like test/regression.js records it."""
    return {"frames": [{"h": h, "n": n} for h, n in frames], "texts": [list(t) for t in texts],
            "strokes": strokes, "blits": 0, "colors": 1}


def test_update_with_a_failing_unit_test_leaves_the_golden_file_alone(tmp_path, capsys):
    make_project(tmp_path, extra={"test/a_test.js": 'print("boom");\n', GOLDEN: "old golden\n"})
    code, out = run(tmp_path, capsys, "--update")
    assert code == 1
    assert "test/a_test.js: FAILED" in out and "golden NOT written" in out
    assert (tmp_path / GOLDEN).read_text() == "old golden\n"


def test_update_with_an_unlisted_test_file_leaves_the_golden_file_alone(tmp_path, capsys):
    make_project(tmp_path, extra={"test/b_test.js": 'print("never run");\n', GOLDEN: "old golden\n"})
    code, out = run(tmp_path, capsys, "--update")
    assert code == 1
    assert "golden NOT written" in out
    assert (tmp_path / GOLDEN).read_text() == "old golden\n"


def test_update_prints_the_differences_before_writing(tmp_path, capsys):
    old = {"one": scenario(), "same": scenario(), "gone": scenario()}
    new = {"one": scenario(frames=(("bb", 7),), strokes=2), "same": scenario(), "fresh": scenario()}
    make_project(tmp_path, results=new, extra={GOLDEN: json.dumps(old)})
    code, out = run(tmp_path, capsys, "--update")
    assert code == 0
    assert "one: strokes 1 -> 2" in out and "0 (commands 5 -> 7)" in out
    assert "gone: missing in new run" in out and "fresh: not in golden" in out
    assert "3 scenario(s) differ" in out and "same:" not in out
    assert out.index("strokes 1 -> 2") < out.index("golden rewritten")
    assert json.loads((tmp_path / GOLDEN).read_text()) == new


def test_update_without_differences_leaves_the_file_untouched(tmp_path, capsys):
    old = json.dumps({"one": SCENARIO})          # other formatting than the tool writes
    make_project(tmp_path, extra={GOLDEN: old})
    code, out = run(tmp_path, capsys, "--update")
    assert code == 0
    assert "no differences" in out and "rewritten" not in out
    assert (tmp_path / GOLDEN).read_text() == old


def test_update_says_that_a_first_golden_file_is_new(tmp_path, capsys):
    make_project(tmp_path)
    code, out = run(tmp_path, capsys, "--update")
    assert code == 0
    assert "golden written (new file): " + GOLDEN in out


def test_diff_names_every_differing_frame():
    old = scenario(frames=[("a", 5)] * 30, texts=[()] * 30)
    new = scenario(frames=[("a", 5) if i % 2 else ("b", 5) for i in range(30)], texts=[()] * 30)
    out = "\n".join(run_tests.diff({"s": old}, {"s": new}))
    named = [int(n) for n in re.findall(r"\d+", out.split("frames differ:")[1])]
    assert named == list(range(0, 30, 2))
    assert max(len(line) for line in out.splitlines()) <= 100


def test_diff_names_the_changed_texts_only():
    keep = ["label %d" % i for i in range(20)]
    old = scenario(frames=[("a", 5)] * 3, texts=[keep + ["+8 dB"]] * 3)
    new = scenario(frames=[("a", 5)] * 3, texts=[keep + ["+8 dB"], keep + ["+9 dB"], keep + ["+9 dB"]])
    out = run_tests.diff({"s": old}, {"s": new})
    assert len(out) == 1
    assert "texts in frames 1, 2: -'+8 dB' +'+9 dB'" in out[0]
    assert "label" not in out[0]


def test_diff_reports_reordered_texts_extra_frames_and_changed_console_lines():
    old = dict(scenario(texts=[("a", "b")]), posts=["x: one", "x: two"])
    new = dict(scenario(frames=[("aa", 5), ("cc", 6)], texts=[("b", "a"), ("z",)]), posts=["x: one", "x: three"])
    out = run_tests.diff({"s": old}, {"s": new})[0]
    assert "frame count 1 -> 2" in out and "frames differ: 1" in out
    assert "texts in frames 0: order changed" in out and "texts in frames 1: +'z'" in out
    assert "posts: -'x: two' +'x: three'" in out
