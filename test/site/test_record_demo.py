"""test_record_demo.py -- unit tests of the frame planning and the file output of tools/record_demo.py.

WHAT  Easing curve, the expansion of scenario steps into per-frame actions and the GIF that save() writes.
WHY   The animation must ramp smoothly and move frequencies on a log scale; a run writes only the GIF the README shows.
USAGE conda run -n m4l-dev python -m pytest test/site/test_record_demo.py
"""
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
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


def test_the_tour_has_the_planned_length():
    """About 14 s."""
    frames = [op for op in record_demo.expand(record_demo.TOUR, record_demo.FPS) if op[0] == "frame"]
    assert len(frames) / record_demo.FPS == pytest.approx(14.0, abs=0.5)


def test_save_writes_only_the_looping_gif(tmp_path):
    """Three different frames at 12.5 fps: one file, an endless loop of 80 ms per frame with the colours kept."""
    colours = [(200, 0, 0), (0, 200, 0), (0, 0, 200)]
    gif = record_demo.save([Image.new("RGB", (8, 6), c) for c in colours], tmp_path, 12.5)
    assert [p.name for p in tmp_path.iterdir()] == ["smoothspace-tour.gif"] and gif == tmp_path / "smoothspace-tour.gif"
    with Image.open(gif) as im:
        assert (im.n_frames, im.info["loop"], im.size) == (3, 0, (8, 6))
        for i, colour in enumerate(colours):
            im.seek(i)
            assert im.info["duration"] == 80
            assert im.convert("RGB").getpixel((4, 3)) == pytest.approx(colour, abs=8)


def test_the_readme_shows_the_recorded_gif():
    """The file name written is the one the README loads."""
    assert f'src="site/media/{record_demo.GIF_NAME}"' in (ROOT / "README.md").read_text()
