"""Geometry of the control column right of the display, read from the patch section files. Max draws text lower
than a comment box's top and clips what does not fit, so the boxes need room: checked are title / label /
numbox stacking, label height, numbox width against the widest value text, overlaps and the device edges.
Also the heading colours: only the three headings are coloured."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from amxd import merge_patch  # noqa: E402

COLUMN_X = 420                  # the display ends at 418; everything from here on is the control column
TITLES = ["SMOOTH", "SPACE", "OUTPUT"]
LABELS = ["Smooth", "Spread", "Focus", "Attack", "Release", "Space", "Width", "Max Cut", "Boost", "Mix", "Output"]
# 7 pt Ableton Sans Bold capitals: the baseline is drawn 8.5 px below the box top (measured in Live)
TITLE_BASELINE = 8.5
# 8.5 pt Ableton Sans Medium in a comment box: line top about 2 px down (see TEXT_TOP), baseline 0.94 x 8.5 = 8.0 px
# below that, descenders another 0.17 x 8.5 = 1.45 px (font metrics): 11.4 px, so 12 whole pixels (computed)
LABEL_MIN_H = 12
# "10.00 ms" in Ableton Sans Medium 9 pt is 37.4 px wide (font metrics), and Live leaves about 3.5 px free on each
# side of the value in a live.numbox (measured on the clipped "10.00 m")
VALUE_MIN_W = 37.4 + 2 * 3.5
# The top rows of a comment box are empty. Line top about 2 px down (measured 7 pt heading baseline 8.5 px minus the
# font ascent 0.94 x 7), so the highest glyph pixel is at least 3 px down (7 pt capitals 3.5, 8.5 pt ascenders 3.8,
# computed): the numbox above may reach over the first three rows
TEXT_TOP = 3
# heading -> theme token; None = fixed violet #b9a2e6, the sidechain colour of the display
HEADING_TOKENS = {"SMOOTH": "themecolor.live_value_arc", "SPACE": None, "OUTPUT": "themecolor.live_play"}
VIOLET = [0xb9 / 255, 0xa2 / 255, 0xe6 / 255, 1.0]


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


def below(found, rect):
    """The numbox directly under a label: same x, nearest top at or below the label's top."""
    return min((n for n in numboxes(found) if n[0] == rect[0] and n[1] >= rect[1]), key=lambda n: n[1])


def test_labels_are_high_enough_and_end_at_or_above_their_numbox():
    found = column(merge_patch())[2]
    assert len(numboxes(found)) == 14
    labels = [b for b in found if b["maxclass"] == "comment" and b["text"] in LABELS]
    assert sorted(b["text"] for b in labels) == sorted(LABELS + ["Attack", "Release", "Focus"])
    for b in labels:
        x, y, w, h = b["presentation_rect"]
        assert h >= LABEL_MIN_H, (b["text"], h)
        assert y + h <= below(found, [x, y, w, h])[1], b["text"]


def test_title_text_is_above_the_first_label_and_there_are_no_lines():
    found = column(merge_patch())[2]
    assert [b for b in found if b["maxclass"] == "live.line"] == []
    for title, first in zip(TITLES, ["Smooth", "Space", "Max Cut"]):
        x, y, w, h = rect_of_text(found, title)
        assert x == rect_of_text(found, first)[0]
        assert h > TITLE_BASELINE, (title, h)
        assert y + h <= rect_of_text(found, first)[1], (title, "title box reaches the label")


def test_headings_are_coloured_and_labels_are_not():
    found = column(merge_patch())[2]
    comments = [b for b in found if b["maxclass"] == "comment" and b["text"] in LABELS + TITLES]
    assert len(comments) == 17
    for b in comments:
        saved = b.get("saved_attribute_attributes", {}).get("textcolor", {}).get("expression")
        if b["text"] in TITLES:
            assert saved == HEADING_TOKENS[b["text"]], b["text"]
            assert "varname" not in b, "a heading is never dimmed"
            if saved is None:
                assert all(abs(a - e) < 0.002 for a, e in zip(b["textcolor"], VIOLET)), b["textcolor"]
        else:
            assert saved == "themecolor.live_control_fg", b["text"]


def test_numboxes_are_wide_enough_and_equal():
    widths = [n[2] for n in numboxes(column(merge_patch())[2])]
    assert widths == [widths[0]] * 14
    assert widths[0] >= VALUE_MIN_W


def test_no_overlap_in_the_column():
    s = []
    for b in column(merge_patch())[2]:
        x, y, w, h = b["presentation_rect"]
        top = TEXT_TOP if b["maxclass"] == "comment" else 0
        s.append([x, y + top, w, h - top])
    hits = [(a, b) for i, a in enumerate(s) for b in s[i + 1:]
            if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]]
    assert hits == []


def test_column_is_inside_the_device():
    width, height, found = column(merge_patch())
    assert [width, height] == [560, 169]
    for b in found:
        x, y, w, h = b["presentation_rect"]
        assert x >= 0 and y >= 0 and x + w <= width and y + h <= height, (b["id"], b["presentation_rect"])
