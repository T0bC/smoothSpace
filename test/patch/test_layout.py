"""Presentation layout of the packed device (560 x 169). The expected rects are written out here from the UI layout:
node knobs at the left, display and node strip in the middle, the control column at the right. Checked: device width,
whole-pixel rects inside the device, no overlaps, nothing on a v8ui, the node dials (node 1 shown, the others parked),
which parameters have a place on the device, and the info texts."""
import re
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from amxd import read_amxd  # noqa: E402

W, H, PARK = 560, 169, 2000
DIAL_Y = [15, 68, 121]          # knob rects below their labels
LABEL_Y = [4, 57, 110]
KNOBS = ["Freq", "Amt", "Q"]
COLS = [424, 469, 514]          # three columns 45 px apart: numboxes 45 px wide, texts and lines 42 px
COLUMN = {
    "Smooth": ["smoothAmt", "spreadOct", "focusAmt", "attackMs", "releaseMs"],
    "Space": ["spaceAmt", "spaceWidthAmt", "spaceFocusAmt", "spaceAttackMs", "spaceReleaseMs"],
    "Output": ["maxCutDb", "maxBoostDb", "mixAmt", "outGainDb"],
}
LABELS = {
    "Smooth": ["Smooth", "Spread", "Focus", "Attack", "Release"],
    "Space": ["Space", "Width", "Focus", "Attack", "Release"],
    "Output": ["Max Cut", "Boost", "Mix", "Output"],
}
FIXED = {"mainView": [58, 4, 360, 133], "nodeStrip": [58, 153, 360, 12], "deltaOn": [424, 4, 44, 16],
         "viewOut": [424, 23, 44, 14], "scType": [471, 4, 85, 15], "scChannel": [471, 23, 85, 14]}
SPACE_LABELS = ["lblSpace", "lblSpWidth", "lblSpFocus", "lblSpAtk", "lblSpRel"]     # "Focus" / "Attack" / "Release" also label Smooth boxes
UNSHOWN = ["rangeLoHz", "rangeHiHz", "selNode"] + ["n%d%s" % (n, k) for n in range(1, 7) for k in ("On",)]


def load():
    """The patcher of the packed device."""
    return json.loads(read_amxd(ROOT / "smoothSpace.amxd")[2])["patcher"]


def boxes(p):
    return [b["box"] for b in p["boxes"]]


def by_var(p):
    return {b["varname"]: b for b in boxes(p) if "varname" in b}


def shown(p):
    """Boxes with a presentation rect that is on the device (parked ones left out)."""
    return [b for b in boxes(p) if b.get("presentation") == 1 and b["presentation_rect"][0] < PARK]


def overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def test_device_width():
    assert load()["openrect"] == [0.0, 0.0, float(W), float(H)]


def test_rects_are_whole_pixels_inside_the_device():
    assert len(shown(load())) >= 39
    for b in shown(load()):
        x, y, w, h = b["presentation_rect"]
        assert [x, y, w, h] == [int(x), int(y), int(w), int(h)], b["id"]
        assert x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= W and y + h <= H, (b["id"], b["presentation_rect"])


def drawn_rect(b):
    """The rect Max really draws: a numbox is 14 high and a dial 37 whatever is saved, a comment as high as one line
    of its font needs (15 px at 7 pt, 17 px at 8.5 / 9 pt; the 8.5 pt value is
    computed: line height 1.2 x size from the font metrics, plus the 6 px of padding the other sizes show). A live.menu draws its box 1 px inside its rect on all
    sides (measured in Live). Other objects keep the saved height."""
    x, y, w, h = b["presentation_rect"]
    if b["maxclass"] == "comment":
        h = {7.0: 15, 8.5: 17, 9.0: 17}[b["fontsize"]]
    else:
        h = {"live.numbox": 14, "live.dial": 37}.get(b["maxclass"], h)
    if b["maxclass"] == "live.menu":
        x, y, w, h = x + 1, y + 1, w - 2, h - 2
    return [x, y, w, h]


# The top rows of a comment box are empty. Line top about 2 px below the rect top (from the measured 7 pt heading
# baseline, 8.5 px, minus the font ascent 0.94 x 7), so the highest glyph pixel is at least 3 px down for the sizes
# used (7 pt capitals 3.5, 8.5 pt ascenders 3.8, computed): a numbox drawn 14 high may end on the first three rows.
TEXT_TOP = 3


def text_rect(b):
    """The saved rect of a label without its empty top rows."""
    x, y, w, h = b["presentation_rect"]
    return [x, y + TEXT_TOP, w, h - TEXT_TOP]


def layout_faults(s):
    """Faults of the shown boxes `s`, given front to back (the first box of a patcher is the front one). Controls never
    overlap and end inside the device. A label may reach over a control with its empty lower part only: it has to lie
    behind the control, and its text line (text_rect) stays clear of it. Labels keep their text lines apart."""
    name = lambda b: b.get("varname") or b.get("text") or b["id"]
    faults = []
    for i, a in enumerate(s):
        x, y, w, h = drawn_rect(a)
        if a["maxclass"] != "comment" and (x + w > W or y + h > H):
            faults.append(("outside", name(a)))
        for j in range(i + 1, len(s)):
            b = s[j]
            labels = [a["maxclass"] == "comment", b["maxclass"] == "comment"]
            if all(labels):
                if overlap(a["presentation_rect"], b["presentation_rect"]):
                    faults.append(("texts", name(a), name(b)))
            elif overlap(drawn_rect(a), drawn_rect(b)):
                if not any(labels):
                    faults.append(("controls", name(a), name(b)))
                    continue
                label, control, behind = (a, b, i > j) if labels[0] else (b, a, j > i)
                if not behind:
                    faults.append(("label in front", name(label), name(control)))
                if overlap(text_rect(label), drawn_rect(control)):
                    faults.append(("text under control", name(label), name(control)))
    return faults


def test_no_shown_boxes_cover_each_other():
    assert layout_faults(shown(load())) == []


def test_same_named_labels_share_a_row():
    """"Attack", "Release" and "Focus" exist for Smooth and for Space: the same name sits at the same height."""
    rows = {}
    for b in shown(load()):
        if b["maxclass"] == "comment" and b["presentation_rect"][0] >= COLS[0]:
            rows.setdefault(b["text"], []).append(tuple(b["presentation_rect"][:2]))
    twice = {text: at for text, at in rows.items() if len(at) > 1}
    assert sorted(twice) == ["Attack", "Focus", "Release"]
    for text, at in twice.items():
        assert len({x for x, _ in at}) == 2 and len({y for _, y in at}) == 1, (text, at)


def test_fixed_rects():
    v = by_var(load())
    assert {name: v[name]["presentation_rect"] for name in FIXED} == FIXED
    assert v["nodeStrip"]["filename"] == "node_strip.js" and v["nodeStrip"]["maxclass"] == "v8ui"
    assert v["nodeStrip"]["textfile"]["autowatch"] == 0 and v["nodeStrip"]["parameter_enable"] == 0
    assert [v["nodeStrip"]["numinlets"], v["nodeStrip"]["numoutlets"]] == [1, 2]
    assert v["mainView"]["border"] == v["nodeStrip"]["border"] == 0


def test_type_menus_form_the_top_row_of_the_node_cells():
    """Six cells across 360 px with 2 px gaps: left edges round(i * 362 / 6). The menu (y 139, 15 high) sits
    is drawn 1 px inside, 140..153, and sits directly on the node strip (y 153), which covers only the empty last
    row of its rect. A cell is 140..165 = 25 px."""
    v = by_var(load())
    xs, ws = [0, 60, 121, 181, 241, 302], [58, 59, 58, 58, 59, 58]
    for n in range(1, 7):
        b = v["n%dType" % n]
        assert b["maxclass"] == "live.menu" and b.get("presentation") == 1 and not b.get("hidden")
        assert b["presentation_rect"] == [58 + xs[n - 1], 139, ws[n - 1], 15], n
        assert [b["usepicture"], b["remapsvgcolors"], b["usesvgviewbox"]] == [1, 1, 1]
        assert b["pictures"] == ["node_type_lowshelf.svg", "node_type_bell.svg", "node_type_highshelf.svg"]
        assert b["saved_attribute_attributes"]["valueof"]["parameter_enum"] == ["Low Shelf", "Bell", "High Shelf"]
        assert "click" in b["annotation"].lower() and b["annotation"] == b["hint"]


def subpaths(path):
    """The closed sub-paths of the one filled path of a filter shape picture (20 x 14, no stroke, nothing else)."""
    svg = path.read_text()
    assert 'width="20" height="14" viewBox="0 0 20 14"' in svg
    assert re.findall(r"<(\w+)", svg) == ["svg", "path"] and "stroke" not in svg, path.name
    d = re.search(r'<path id="curve" d="([^"]+)" fill="black"', svg).group(1)
    return [[(float(a), float(b)) for a, b in re.findall(r"[ML] ?([\d.]+) ([\d.]+)", part)]
            for part in d.split("Z") if part.strip()]


def area(poly):
    """Signed area (the sign is the winding direction)."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


def filled(parts, x, y):
    """Nonzero fill rule: is the point painted?"""
    wind = 0
    for poly in parts:
        for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
            if (ay <= y) != (by <= y) and ax + (y - ay) * (bx - ax) / (by - ay) > x:
                wind += 1 if by > ay else -1
    return wind != 0


def pictures(patch):
    """The three pictures a patcher names, in the enum order Low Shelf, Bell, High Shelf."""
    return [ROOT / name for name in by_var(patch)["n1Type"]["pictures"]]


def edge_ys(parts, right):
    """(lowest, highest) y of the outline points at the left or right end of the picture."""
    pts = [p for poly in parts for p in poly]
    x = (max if right else min)(p[0] for p in pts)
    ys = [y for px, y in pts if abs(px - x) < 0.6]
    return min(ys), max(ys)


def test_type_pictures_are_filled_shapes_that_use_the_picture():
    patch = json.loads(read_amxd(ROOT / "smoothSpace.amxd")[2])["patcher"]
    for picture in pictures(patch):
        parts = subpaths(picture)
        assert len({area(p) > 0 for p in parts}) == 1, "one winding: the fill rule cuts nothing out"
        assert all(abs(area(p)) > 0.5 for p in parts), picture.name
        xs = [x for poly in parts for x, _ in poly]
        ys = [y for poly in parts for _, y in poly]
        assert min(xs) >= 0 and max(xs) <= 20 and min(ys) >= 0 and max(ys) <= 14, picture.name
        assert max(xs) - min(xs) >= 0.8 * 20 and max(ys) - min(ys) >= 0.65 * 14, picture.name


def test_type_pictures_show_their_filter_shapes():
    """Both amount directions: a shelf forks into a boost and a cut branch at its end, the bell opens into a loop."""
    patch = json.loads(read_amxd(ROOT / "smoothSpace.amxd")[2])["patcher"]
    low, bell, high = [subpaths(p) for p in pictures(patch)]
    top, bottom = edge_ys(low, False)
    assert top < 2.5 and bottom > 11.5 and not filled(low, 2, 7)          # two branches at the left
    assert filled(low, 2, 2.5) and filled(low, 2, 11.5) and filled(low, 17, 7)
    top, bottom = edge_ys(low, True)
    assert top > 6 and bottom < 8                                         # one centre line at the right

    def points(parts, mirror):
        return sorted((round(20 - x if mirror else x, 1), round(y, 1)) for poly in parts for x, y in poly)

    assert points(high, False) == points(low, True)                       # the high shelf is the mirror image
    assert points(bell, False) == points(bell, True)
    for right in (False, True):
        top, bottom = edge_ys(bell, right)
        assert top > 6 and bottom < 8                                     # centre line stubs
    assert filled(bell, 2, 7) and filled(bell, 10, 2.5) and filled(bell, 10, 11.5)
    assert not filled(bell, 10, 7) and not filled(bell, 10, 4.5) and not filled(bell, 10, 9.5)


def test_node_one_dials_shown_others_parked_on_the_same_slots():
    v = by_var(load())
    for n in range(1, 7):
        for k, knob in enumerate(KNOBS):
            b = v["n%d%s" % (n, knob)]
            x, y, w, h = b["presentation_rect"]
            assert b["presentation"] == 1 and [y, w, h] == [DIAL_Y[k], 50, 39], b["varname"]
            assert b["saved_attribute_attributes"]["valueof"]["parameter_longname"].startswith("%d " % n)
            assert b["showname"] == 0, "the static label names the knob"
            if n == 1:
                assert x == 4 and not b.get("hidden")
            else:
                assert x >= PARK and b["hidden"] == 1, b["varname"]


def test_dial_labels():
    v = by_var(load())
    for k, (var, text) in enumerate([("lblFreq", "Freq"), ("lblAmt", "Amount"), ("lblQ", "Q")]):
        assert v[var]["text"] == text
        assert v[var]["presentation_rect"] == [4, LABEL_Y[k], 50, 11]


def test_column_order_labels_above_boxes():
    v = by_var(load())
    named = by_var(load())
    texts = {b.get("text"): b for b in shown(load())
             if b["maxclass"] == "comment" and b.get("varname") not in SPACE_LABELS}
    for col, group in enumerate(["Smooth", "Space", "Output"]):
        header = texts[group.upper()]["presentation_rect"]
        assert header[0] == COLS[col] and header[2] == 42 and header[1] == 37 and header[3] == 10
        for row, (var, label) in enumerate(zip(COLUMN[group], LABELS[group])):
            assert v[var]["presentation_rect"] == [COLS[col], 60 + 23 * row, 45, 13], var
            comment = named[SPACE_LABELS[row]] if group == "Space" else texts[label]
            assert comment["text"] == label
            assert comment["presentation_rect"] == [COLS[col], 48 + 23 * row, 42, 12], label
    assert [b for b in boxes(load()) if b["maxclass"] == "live.line"] == []


def test_box_labels_are_one_step_larger_than_the_headings():
    """The labels above the numboxes are 8.5 pt; headings stay 7 pt, knob labels 9 pt."""
    sizes = {}
    for b in shown(load()):
        if b["maxclass"] == "comment":
            sizes.setdefault(b["fontsize"], []).append(b["text"])
    assert sorted(sizes) == [7.0, 8.5, 9.0]
    assert sorted(sizes[8.5]) == sorted(sum(LABELS.values(), []))
    assert sorted(sizes[7.0]) == ["OUTPUT", "SMOOTH", "SPACE"]
    assert sorted(sizes[9.0]) == ["Amount", "Freq", "Q"]


def test_release_boxes_end_where_the_node_cells_end():
    """A numbox draws its box from rect y + 1 up to rect y + 13 (measured in Live)."""
    v = by_var(load())
    y, h = v["nodeStrip"]["presentation_rect"][1::2]
    assert y + h == 165
    for name in ("releaseMs", "spaceReleaseMs"):
        assert v[name]["presentation_rect"][1] + 13 == 165, name


def test_percent_boxes_show_a_fill_bar():
    v = by_var(load())
    assert v["smoothAmt"]["appearance"] == 3   # bipolar
    assert [v[n]["appearance"] for n in ("focusAmt", "spaceAmt", "spaceFocusAmt", "spaceWidthAmt", "mixAmt")] == [2, 2, 2, 2, 2]


def test_delta_button_says_delta():
    v = by_var(load())
    assert [v["deltaOn"]["text"], v["deltaOn"]["texton"]] == ["Delta", "Delta"]


def test_delta_button_is_as_wide_as_the_out_button_below_it():
    v = by_var(load())
    delta, out = v["deltaOn"]["presentation_rect"], v["viewOut"]["presentation_rect"]
    assert (delta[0], delta[2]) == (out[0], out[2])
    assert delta[1] + delta[3] <= out[1]


def test_set_route_outlets_reach_the_box_of_their_token():
    """`receive ---set` route: outlet k is token k of its text, wired to the control of that name; one more outlet for unmatched messages, not wired."""
    p = load()
    route = next(b for b in boxes(p) if b.get("text", "").startswith("route rangeLoHz "))
    tokens = route["text"].split()[1:]
    assert tokens == ["rangeLoHz", "rangeHiHz", "selNode"]
    assert route["numoutlets"] == len(route["outlettype"]) == len(tokens) + 1
    ids = {b["id"]: b.get("varname") for b in boxes(p)}
    wires = sorted((ln["patchline"]["source"][1], ids[ln["patchline"]["destination"][0]]) for ln in p["lines"]
                   if ln["patchline"]["source"][0] == route["id"])
    assert wires == list(enumerate(tokens))


def test_nothing_refers_to_the_removed_analyzer_switch():
    """The spectrum is always shown: no switch, parameter, message or picture for turning it off."""
    pattern = re.compile(r"analyzeOn|analyzer\.svg|\b[Aa]nalyze\b")
    files = [*ROOT.glob("*.js"), *ROOT.glob("js/**/*.js"), *ROOT.glob("src/**/*.json"), ROOT / "project.json"]
    hits = [str(f.relative_to(ROOT)) for f in files if pattern.search(f.read_text())]
    if pattern.search(json.dumps(load())):
        hits.append("smoothSpace.amxd")
    assert hits == []
    assert not (ROOT / "analyzer.svg").exists()


def test_every_parameter_that_should_be_visible_is():
    params = [b for b in boxes(load()) if b.get("parameter_enable") == 1]
    assert len(params) == 51   # 16 global + Delta + 30 node + Selected Node, Output View, SC From, SC Tap
    missing = [b["varname"] for b in params if b.get("presentation") != 1]
    assert sorted(missing) == sorted(UNSHOWN)


def test_old_about_boxes_are_gone():
    names = [b.get("filename") for b in boxes(load())]
    assert "info_icon.js" not in names and "update_dot.js" not in names
    assert not (ROOT / "info_icon.js").exists() and not (ROOT / "update_dot.js").exists()
    listed = json.loads((ROOT / "project.json").read_text())["network_files"]["launchbrowser"]
    assert listed == ["about_link.js"]


def test_info_texts():
    for b in boxes(load()):
        if b.get("presentation") != 1 or b["maxclass"] in ("comment", "live.line"):
            continue
        name = b.get("varname", b["id"])
        assert len(b.get("annotation", "")) > 20, name
        if name == "mainView":
            # Live draws the hint over the lower edge of the box, on top of nodes that can be dragged: Info View only
            assert "hint" not in b
        elif b["maxclass"] == "v8ui":
            assert b.get("hint"), name
        else:
            assert b.get("annotation_name"), name
