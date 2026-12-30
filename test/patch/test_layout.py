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
FIXED = {"mainView": [58, 4, 360, 133], "nodeStrip": [58, 154, 360, 11], "deltaOn": [424, 4, 44, 16],
         "viewOut": [424, 23, 44, 14], "scType": [471, 4, 85, 15], "scChannel": [471, 23, 85, 14]}
SPACE_LABELS = ["lblSpace", "lblSpWidth", "lblSpFocus", "lblSpAtk", "lblSpRel"]     # "Focus" / "Attack" / "Release" also label Smooth boxes
UNSHOWN = ["rangeLoHz", "rangeHiHz", "selNode"] + ["n%d%s" % (n, k) for n in range(1, 7) for k in ("On",)]


def load():
    """The patcher of the packed device."""
    return json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]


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
    of its font needs (15 px at 7 / 7.5 pt, 17 px at 9 pt). Other objects keep the saved height."""
    x, y, w, h = b["presentation_rect"]
    if b["maxclass"] == "comment":
        h = {7.0: 15, 7.5: 15, 9.0: 17}[b["fontsize"]]
    else:
        h = {"live.numbox": 14, "live.dial": 37}.get(b["maxclass"], h)
    return [x, y, w, h]


# A comment box draws its text a few px below its top (baseline 8.5 px down at 7 pt), so its first row is empty: a
# numbox drawn 14 high may end on that row.
TEXT_TOP = 1


def text_rect(b):
    """The saved rect of a label without its empty top row."""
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
    directly on the node strip (y 154), never over it, so a cell is 139..165 = 26 px."""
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


def curve_heights(path):
    """(left end, peak, right end) of the filter curve in a picture: the mean y of its filled outline's points
    in the leftmost and rightmost pixel column, and the smallest y (highest point on screen)."""
    svg = path.read_text()
    assert 'viewBox="0 0 58 15"' in svg
    curve = re.search(r'<path id="curve" d="([^"]+)"', svg).group(1)
    pts = [(float(a), float(b)) for a, b in re.findall(r"[ML] ?([\d.]+) ([\d.]+)", curve)]
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)

    def mean(x):
        ys = [y for px, y in pts if abs(px - x) < 0.6]
        return sum(ys) / len(ys)

    return mean(x0), min(y for _, y in pts), mean(x1)


def test_type_pictures_show_their_filter_shapes():
    """The three pictures the packed device names, in the enum order Low Shelf, Bell, High Shelf."""
    patch = json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]
    low, mid, high = [ROOT / name for name in by_var(patch)["n1Type"]["pictures"]]
    left, _, right = curve_heights(low)
    assert right - left > 4                  # starts high, ends low (SVG y grows downwards)
    left, _, right = curve_heights(high)
    assert left - right > 4
    left, peak, right = curve_heights(mid)
    assert abs(left - right) < 0.5 and left - peak > 4
    for picture in (low, mid, high):
        svg = picture.read_text()
        tri = re.search(r'<path id="triangle" d="M(\d+) (\d+)L(\d+) (\d+)L(\d+) (\d+)Z"', svg)
        ax, ay, bx, by, cx, cy = map(int, tri.groups())
        assert ax > 40 and bx <= 58 and ay == by and cy > ay      # points down, at the right end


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
            assert v[var]["presentation_rect"] == [COLS[col], 59 + 24 * row, 45, 13], var
            comment = named[SPACE_LABELS[row]] if group == "Space" else texts[label]
            assert comment["text"] == label
            assert comment["presentation_rect"] == [COLS[col], 48 + 24 * row, 42, 11], label
    assert [b for b in boxes(load()) if b["maxclass"] == "live.line"] == []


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
    """`receive ---set` route: outlet k is token k of its text, wired to the control of that name (so the Delta echo
    arrives at the Delta button); one more outlet for unmatched messages, not wired."""
    p = load()
    route = next(b for b in boxes(p) if b.get("text", "").startswith("route rangeLoHz "))
    tokens = route["text"].split()[1:]
    assert "deltaOn" in tokens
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
        hits.append("smotheSpace.amxd")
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
        if b["maxclass"] == "v8ui":
            assert b.get("hint"), name
        else:
            assert b.get("annotation_name"), name
