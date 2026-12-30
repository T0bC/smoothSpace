"""test_record_demo.py -- unit tests of the frame planning of tools/record_demo.py.

WHAT  Easing curve and the expansion of scenario steps into per-frame actions.
WHY   The animations must ramp smoothly, move frequencies on a log scale and end where they started.
USAGE conda run -n m4l-dev python -m pytest test/site/test_record_demo.py
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import record_demo  # noqa: E402


def test_easing_starts_flat_and_is_symmetric():
    """Smoothstep: ends fixed, half way in the middle, slow at the start."""
    assert [record_demo.ease(t) for t in (0, 0.5, 1)] == [0, 0.5, 1]
    assert record_demo.ease(0.1) == pytest.approx(0.028)
    assert record_demo.ease(0.9) == pytest.approx(1 - 0.028)


def test_ramp_expands_to_one_recorded_frame_per_step():
    """200 ms at 20 fps are 4 frames; percent values are eased from the value set before and end on the target."""
    ops = record_demo.expand([("set", {"smoothAmt": 0}), ("ramp", 200, {"smoothAmt": 60})], 20)
    assert ops[0] == ("set", {"smoothAmt": 0})
    assert [op[0] for op in ops[1:]] == ["frame"] * 4
    assert [op[1]["smoothAmt"] for op in ops[1:]] == pytest.approx([9.375, 30, 50.625, 60])


def test_frequencies_ramp_on_a_log_scale():
    """Half way from 20 Hz to 2000 Hz is 200 Hz."""
    ops = record_demo.expand([("set", {"rangeLoHz": 20}), ("ramp", 100, {"rangeLoHz": 2000})], 20)
    assert [op[1]["rangeLoHz"] for op in ops[1:]] == pytest.approx([200, 2000])


def test_hold_and_settle():
    """A hold records unchanged frames; a settle runs the clock without recording and keeps other steps as they are."""
    ops = record_demo.expand([("scene", "pad_lead"), ("settle", 500), ("hold", 150)], 20)
    assert ops == [("scene", "pad_lead"), ("settle", 500), ("frame", {}), ("frame", {}), ("frame", {})]


@pytest.mark.parametrize("name", ["HERO", "TOUR"])
def test_scenarios_have_the_planned_length(name):
    """Hero 8 s (two signal loops of 4 s), tour about 14 s."""
    fps = record_demo.FORMAT[name.lower()][0]
    frames = [op for op in record_demo.expand(getattr(record_demo, name), fps) if op[0] == "frame"]
    assert len(frames) / fps == pytest.approx({"HERO": 8.0, "TOUR": 14.0}[name], abs=0.5 if name == "TOUR" else 0.01)


def test_hero_ends_as_it_starts():
    """The loop has no jump: the last values of Smooth and Space are the first ones."""
    ops = record_demo.expand(record_demo.HERO, 20)
    start, end = {}, {}
    for op in ops:
        if op[0] in ("set", "frame"):
            end.update(op[1])
        if op[0] == "set":
            start.update(op[1])
    assert {k: end[k] for k in ("smoothAmt", "spaceAmt")} == {k: start[k] for k in ("smoothAmt", "spaceAmt")} == {"smoothAmt": 0, "spaceAmt": 0}
