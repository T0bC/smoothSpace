"""Geometry of the control column right of the display, read from the patch section files. Max draws text lower
than a comment box's top and clips what does not fit, so the boxes need room: checked are title / line / label /
numbox stacking, label height, numbox width against the widest value text, overlaps and the device edges."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from amxd import merge_patch  # noqa: E402

COLUMN_X = 420                  # the display ends at 418; everything from here on is the control column
TITLES = ["SMOOTH", "SPACE", "OUTPUT"]
LABELS = ["Smooth", "Spread", "Focus", "Attack", "Release", "Space", "Sp Atk", "Sp Rel", "Max Cut", "Boost", "Mix",
          "Output"]
# 7 pt Ableton Sans Bold capitals: the baseline is drawn 8.5 px below the box top (measured in Live)
TITLE_BASELINE = 8.5
# 7.5 pt text in a comment box needs 11 px to show its descenders
LABEL_MIN_H = 11
# "10.00 ms" in Ableton Sans Medium 9 pt is 37.4 px wide (font metrics), and Live leaves about 3.5 px free on each
# side of the value in a live.numbox (measured on the clipped "10.00 m")
VALUE_MIN_W = 37.4 + 2 * 3.5
# a live.line paints up to 1 px above its rect (measured in Live)
LINE_BLEED = 1


def column(patch):
    """(device width, height, boxes of the control column) of a merged patch."""
    patcher = patch["patcher"]
    found = [b["box"] for b in patcher["boxes"]
             if b["box"].get("presentation") == 1 and COLUMN_X <= b["box"]["presentation_rect"][0] < 2000]
    return patcher["openrect"][2], patcher["openrect"][3], found


def rect_of_text(found, text):
    """Rect of the comment box with this text."""
    return next(b["presentation_rect"] for b in found if b["maxclass"] == "comment" and b["text"] == text)


def numboxes(found):
    """Rects of the column's numboxes."""
    return [b["presentation_rect"] for b in found if b["maxclass"] == "live.numbox"]


def lines(found):
    """Rects of the separator lines, left to right."""
    return sorted(b["presentation_rect"] for b in found if b["maxclass"] == "live.line")


def below(found, rect):
    """The numbox directly under a label: same x, nearest top at or below the label's top."""
    return min((n for n in numboxes(found) if n[0] == rect[0] and n[1] >= rect[1]), key=lambda n: n[1])


def test_labels_are_high_enough_and_end_at_or_above_their_numbox():
    found = column(merge_patch())[2]
    assert len(numboxes(found)) == 12
    for text in LABELS:
        x, y, w, h = rect_of_text(found, text)
        assert h >= LABEL_MIN_H, (text, h)
        assert y + h <= below(found, [x, y, w, h])[1], text


def test_title_text_is_above_the_line_and_the_line_above_the_first_label():
    found = column(merge_patch())[2]
    assert len(lines(found)) == 3
    for title, first, line in zip(TITLES, ["Smooth", "Space", "Max Cut"], lines(found)):
        x, y, w, h = rect_of_text(found, title)
        assert x == line[0]
        assert h > TITLE_BASELINE, (title, h)
        assert y + h <= line[1], (title, "title box reaches the line")
        assert y + TITLE_BASELINE + LINE_BLEED <= line[1], (title, "the line cuts the title text")
        assert line[1] + line[3] <= rect_of_text(found, first)[1], (first, "the line cuts the label")


def test_numboxes_are_wide_enough_and_equal():
    widths = [n[2] for n in numboxes(column(merge_patch())[2])]
    assert widths == [widths[0]] * 12
    assert widths[0] >= VALUE_MIN_W


def test_no_overlap_in_the_column():
    s = [b["presentation_rect"] for b in column(merge_patch())[2]]
    hits = [(a, b) for i, a in enumerate(s) for b in s[i + 1:]
            if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]]
    assert hits == []


def test_column_is_inside_the_device():
    width, height, found = column(merge_patch())
    assert [width, height] == [560, 169]
    for b in found:
        x, y, w, h = b["presentation_rect"]
        assert x >= 0 and y >= 0 and x + w <= width and y + h <= height, (b["id"], b["presentation_rect"])
