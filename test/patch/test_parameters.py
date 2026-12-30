"""Live parameters of the packed device and their wiring to gen~ and to the view. The expected table is written out here
(names, ranges, defaults as specified for the device); the gen~ side is parsed from gen/fft_engine.genexpr and gen/io.genexpr. The wiring tests follow
the patchlines: every parameter must reach `send ---param` / `send ---view` under the right name and scale, and every name the
display may send through `receive ---set` must come back to the matching control."""
import json
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from amxd import read_amxd  # noqa: E402

GEN_TEXT = "".join((ROOT / "gen" / n).read_text() for n in ("fft_engine.genexpr", "io.genexpr"))

FLOAT, INT, ENUM = 0, 1, 2
FLOAT_UNIT, TIME, HERTZ, DB, PERCENT, CUSTOM, UNIT_INT = 1, 2, 3, 4, 5, 9, 0
Q_LO, Q_HI, Q_DEFAULT = 0.27, 5.7, 1.4142


def q_to_oct(q):
    """Bandwidth in octaves of a filter with quality q: the two half-power frequencies f2 / f1 = 2^oct satisfy
    f2 - f1 = f0 / q and f1 * f2 = f0^2, so with f0 = 1: f2 = sqrt(1 + 1 / (4 q^2)) + 1 / (2 q)."""
    return 2.0 * math.log2(math.sqrt(1.0 + 0.25 / (q * q)) + 0.5 / q)


def oct_to_q(octaves):
    """Quality of a filter whose half-power frequencies f0 * 2^(+-octaves / 2) are that far apart: f0 / (f2 - f1)."""
    return 1.0 / (2.0 ** (octaves / 2.0) - 2.0 ** (-octaves / 2.0))


def run_expr(text, x):
    """Value of a one-inlet Max `expr` object text for the float input x (only the functions the refpage lists)."""
    body = re.fullmatch(r"expr (.+)", text).group(1).replace("\\,", ",").replace("$f1", "(%r)" % float(x))
    names = dict(log=math.log, exp=math.exp, sqrt=math.sqrt, sinh=math.sinh, pow=pow)
    return eval(body, {"__builtins__": {}}, names)
OFF_ON = ["Off", "On"]
TYPES = ["Low Shelf", "Bell", "High Shelf"]


def num(longname, obj, var, lo, hi, default, unit, scale=1.0):
    """Table row of a float parameter."""
    return dict(longname=longname, obj=obj, var=var, kind=FLOAT, lo=lo, hi=hi, default=default, unit=unit, scale=scale)


def enum(longname, obj, var, items, default, scale=1.0):
    """Table row of an enum / toggle parameter."""
    return dict(longname=longname, obj=obj, var=var, kind=ENUM, items=items, default=default, scale=scale)


NB, DIAL, TEXT, MENU = "live.numbox", "live.dial", "live.text", "live.menu"
TABLE = [
    num("Smooth", NB, "smoothAmt", -100, 100, 50, PERCENT, 0.01),
    num("Spread", NB, "spreadOct", 0.25, 3, 1, CUSTOM),
    num("Focus", NB, "focusAmt", 0, 100, 50, PERCENT, 0.01),
    num("Attack", NB, "attackMs", 0.5, 500, 5, TIME),
    num("Release", NB, "releaseMs", 10, 5000, 120, TIME),
    num("Space", NB, "spaceAmt", 0, 100, 50, PERCENT, 0.01),
    num("Space Attack", NB, "spaceAttackMs", 0.5, 500, 10, TIME),
    num("Space Release", NB, "spaceReleaseMs", 10, 5000, 100, TIME),
    num("Max Cut", NB, "maxCutDb", 1, 24, 12, DB),
    num("Max Boost", NB, "maxBoostDb", 0, 12, 6, DB),
    num("Range Low", NB, "rangeLoHz", 20, 20000, 20, HERTZ),
    num("Range High", NB, "rangeHiHz", 20, 20000, 20000, HERTZ),
    num("Mix", NB, "mixAmt", 0, 200, 100, PERCENT, 0.01),
    num("Output", NB, "outGainDb", -12, 12, 0, DB),
    enum("Delta", TEXT, "deltaOn", OFF_ON, 0),
    num("Space Width", NB, "spaceWidthAmt", 0, 100, 0, PERCENT, 0.0025),   # 100 % = 0.25 oct per side
]
NODE_FREQ = [60, 200, 800, 3000, 8000, 16000]
NODE_AMT = [0, 0, 0, 0, 0, 0]
NODE_TYPE = [0, 1, 1, 1, 1, 2]
NODE_ON = [1, 0, 0, 0, 0, 1]
for n in range(1, 7):
    TABLE += [
        enum("%d On" % n, TEXT, "n%dOn" % n, OFF_ON, NODE_ON[n - 1]),
        enum("%d Type" % n, MENU, "n%dType" % n, TYPES, NODE_TYPE[n - 1]),
        num("%d Freq" % n, DIAL, "n%dFreq" % n, 20, 20000, NODE_FREQ[n - 1], HERTZ),
        num("%d Amount" % n, DIAL, "n%dAmt" % n, -100, 100, NODE_AMT[n - 1], PERCENT, 0.01),
        num("%d Q" % n, DIAL, "n%dQ" % n, Q_LO, Q_HI, Q_DEFAULT, FLOAT_UNIT),
    ]
# view state: stored with the set, not automatable, no undo step
VIEW = [
    dict(longname="Selected Node", obj=NB, var="selNode", kind=INT, lo=1, hi=6, default=1, unit=UNIT_INT),
    dict(longname="Output View", obj=TEXT, var="viewOut", kind=ENUM, items=OFF_ON, default=0),
]
# one control for two gen~ Params (spaceLoDb / spaceHiDb, mapping: test_engine.py)
SPACE_FOCUS = num("Space Focus", NB, "spaceFocusAmt", 0, 100, 66, PERCENT)
# names the display / node strip may write back
SETTABLE = ["n%d%s" % (n, k) for n in range(1, 7) for k in ("On", "Type", "Freq", "Amt", "Width")]
SETTABLE += ["rangeLoHz", "rangeHiHz", "selNode", "deltaOn"]


def patch():
    """The patcher of the packed device."""
    return json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]


def boxes_by_id():
    """{id: box} of the top level (gen~ reuses ids inside)."""
    return {w["box"]["id"]: w["box"] for w in json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]["boxes"]}


def param_boxes():
    """{longname: box} of every parameter-enabled box in the packed device."""
    out = {}
    for w in json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]["boxes"]:
        b = w["box"]
        if b.get("parameter_enable") == 1:
            out[b["saved_attribute_attributes"]["valueof"]["parameter_longname"]] = b
    return out


def valueof(box):
    """The parameter attributes of a box."""
    return box["saved_attribute_attributes"]["valueof"]


def gen_params():
    """{name: (default, min, max)} of the gen~ Param declarations (min / max None where not declared)."""
    out = {}
    for line in GEN_TEXT.splitlines():
        if not line.startswith("Param "):
            continue
        body = line[len("Param "):].split(";")[0]
        for name, args in re.findall(r"(\w+)\(([^()]*)\)", body):
            parts = [a.strip() for a in args.split(",")]
            kw = dict(a.split("=") for a in parts[1:])
            out[name] = (float(parts[0]), float(kw["min"]) if "min" in kw else None, float(kw["max"]) if "max" in kw else None)
    return out


def lines():
    """[((source id, outlet), (destination id, inlet))] of the top level."""
    return [(tuple(w["patchline"]["source"]), tuple(w["patchline"]["destination"]))
            for w in json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]["lines"]]


def targets(box_id, outlet=0):
    """[(destination id, inlet)] of one outlet."""
    return [(d, i) for (s, o), (d, i) in lines() if s == box_id and o == outlet]


def text_of(box_id):
    """Object text of a box."""
    return boxes_by_id()[box_id].get("text", "")


def echo(box):
    """Follow outlet 0 of a parameter box: [* k] -> prepend <name> -> send ---x. Returns (bus, name, scale)."""
    nxt = targets(box["id"])
    assert len(nxt) == 1, "%s: outlet 0 must feed exactly one echo chain, got %s" % (box["varname"], [text_of(d) for d, _ in nxt])
    node, scale = nxt[0][0], 1.0
    if text_of(node).startswith("expr "):
        (node, _), = targets(node)
    mul = re.fullmatch(r"\* ([0-9.]+)", text_of(node))
    if mul:
        scale = float(mul.group(1))
        (node, _), = targets(node)
    pre = re.fullmatch(r"prepend (\w+)", text_of(node))
    assert pre, "%s: expected prepend, got %r" % (box["varname"], text_of(node))
    (snd, _), = targets(node)
    bus = re.fullmatch(r"send (---\w+)", text_of(snd))
    assert bus, "%s: expected send, got %r" % (box["varname"], text_of(snd))
    return bus.group(1), pre.group(1), scale


def receivers(boxes, bus):
    """Every (box text or varname, inlet) fed by `receive <bus>` boxes."""
    out = []
    for i, b in boxes.items():
        if b.get("text") == "receive " + bus:
            out += [(boxes_by_id()[d].get("varname") or boxes_by_id()[d].get("text"), inl) for d, inl in targets(i)]
    return sorted(out)


def bus_name(var):
    """Name on ---param / ---set of the control with this scripting name (the node Q dials and Space Width speak octaves there)."""
    if var == "spaceWidthAmt":
        return "spaceWidthOct"
    return re.sub(r"^(n[1-6])Q$", r"\1Width", var)


def is_q(p):
    """Is this table row a node Q dial?"""
    return bool(re.fullmatch(r"n[1-6]Q", p["var"]))


def test_parameter_set_is_exactly_the_specified_one():
    """All DSP and view parameters exist (plus the sidechain routing menus); no template leftovers."""
    want = {p["longname"] for p in TABLE + VIEW + [SPACE_FOCUS]} | {"SC From", "SC Tap"}
    assert set(param_boxes()) == want


def test_parameter_types_ranges_defaults():
    """Object class, scripting name, type, range / items, default, unit style and modulation mode per parameter."""
    boxes = param_boxes()
    for p in TABLE + VIEW + [SPACE_FOCUS]:
        b = boxes[p["longname"]]
        v = valueof(b)
        name = p["longname"]
        assert (b["maxclass"], b["varname"], v["parameter_type"]) == (p["obj"], p["var"], p["kind"]), name
        assert v["parameter_initial_enable"] == 1, name
        assert v["parameter_initial"] == [p["default"]], name
        if p["kind"] == ENUM:
            assert v["parameter_enum"] == p["items"] and v["parameter_mmax"] == len(p["items"]) - 1, name
            assert v["parameter_modmode"] == 0, name
        else:
            assert (v["parameter_mmin"], v["parameter_mmax"], v["parameter_unitstyle"]) == (p["lo"], p["hi"], p["unit"]), name
            assert v["parameter_modmode"] == (2 if p["kind"] == FLOAT else 0), name
        if p["var"] == "spaceFocusAmt":
            assert v["parameter_shortname"] == "Space Focus"
        if p["var"] == "spaceWidthAmt":
            assert v["parameter_shortname"] == "Space Width" and b["appearance"] == 2
        if p["obj"] == TEXT:
            assert b["outputmode"] == 1 and [b["automation"], b["automationon"]] == OFF_ON, name
        if is_q(p):
            assert "parameter_units" not in v, name
        if p.get("unit") == CUSTOM:
            assert v["parameter_units"].endswith(" oct"), name


def test_view_state_is_visible_only_without_undo_and_deferred():
    """Selected Node and Output View: visibility 3 (stored with the set, not automatable), no undo step, deferred;
    every DSP parameter is automatable."""
    boxes = param_boxes()
    for p in VIEW:
        v = valueof(boxes[p["longname"]])
        got = (v.get("parameter_invisible"), v.get("parameter_visible_undoable"), v.get("parameter_defer"))
        assert got == (3, 0, 1), p["longname"]
    for p in TABLE:
        assert valueof(boxes[p["longname"]]).get("parameter_invisible", 0) == 0, p["longname"]


def test_exponential_scaling_keeps_low_end_usable():
    """Frequencies: mid travel sits near the geometric centre. Times: mid travel is far below the linear mean."""
    boxes = param_boxes()
    for p in TABLE:
        if p.get("unit") not in (HERTZ, TIME):
            continue
        v = valueof(boxes[p["longname"]])
        mid = p["lo"] + (p["hi"] - p["lo"]) * 0.5 ** v["parameter_exponent"]
        geo = (p["lo"] * p["hi"]) ** 0.5
        factor = 1.2 if p["unit"] == HERTZ else 2.5
        assert geo / factor <= mid <= geo * factor, "%s: mid %.1f vs geometric %.1f" % (p["longname"], mid, geo)


def test_every_control_has_info_text():
    """annotation, annotation_name, hint and parameter_annotation_name on each parameter control."""
    for name, b in param_boxes().items():
        if name in ("SC From", "SC Tap"):
            continue
        assert len(b["annotation"]) > 30 and b["hint"] == b["annotation"], name
        assert b["annotation_name"] == valueof(b)["parameter_annotation_name"] == name, name


def test_node_amount_info_text():
    """Each node's amount dial says it weights Smooth only, and that Space is not affected."""
    for n in range(1, 7):
        box = param_boxes()["%d Amount" % n]
        text = ("Node %d Amount: how strongly Smooth works here. Negative values spare this area, "
                "positive values work harder on it. Space is not affected." % n)
        assert box["annotation"] == text, n
        assert box["hint"] == text, n


@pytest.mark.parametrize("name,text", [
    ("Max Cut", "Max Cut: the largest reduction the processing may apply at Mix 100 %. It also sets the scale of Space."),
    ("Max Boost", "Max Boost: the largest boost the processing may apply at Mix 100 % when Smooth is below 0."),
    ("Smooth", "Smooth: how much resonances are turned down. Above 0 cuts the peaks that stick out, below 0 boosts them. "
               "At sample rates of 88.2 kHz and above, low resonances are cut less."),
])
def test_limit_info_texts(name, text):
    box = param_boxes()[name]
    assert box["annotation"] == text
    assert box["hint"] == text


def test_defaults_and_ranges_match_gen():
    """Parameter default times its scale = the gen~ Param default; the scaled range fits the Param's min / max."""
    gen = gen_params()
    for p in TABLE:
        d, lo, hi = gen[bus_name(p["var"])]
        if is_q(p):
            continue                                          # converted: test_q_default_and_range_in_gen_units
        assert abs(p["scale"] * p["default"] - d) < 1e-9, p["var"]
        real = valueof(param_boxes()[p["longname"]])
        assert abs(real["parameter_initial"][0] * p["scale"] - d) < 1e-9, p["var"]
        if p["kind"] == ENUM:
            rmin, rmax = 0, real["parameter_mmax"]
        else:
            rmin, rmax = real["parameter_mmin"] * p["scale"], real["parameter_mmax"] * p["scale"]
        assert lo is None or rmin >= lo - 1e-9, p["var"]
        assert hi is None or rmax <= hi + 1e-9, p["var"]


def test_dsp_parameters_echo_to_param_bus():
    """Each DSP parameter sends `<gen name> <value in gen units>` into send ---param."""
    boxes = param_boxes()
    for p in TABLE:
        bus, name, scale = echo(boxes[p["longname"]])
        assert (bus, name) == ("---param", bus_name(p["var"])), p["longname"]
        assert abs(scale - p["scale"]) < 1e-12, p["longname"]


def test_view_parameters_echo_to_view_bus():
    """Selected Node / Output View go to send ---view, unscaled."""
    boxes = param_boxes()
    for p in VIEW:
        assert echo(boxes[p["longname"]]) == ("---view", p["var"], 1.0), p["longname"]


def test_only_declared_names_reach_gen():
    """Everything fed into send ---param is a declared gen~ Param, and nothing else reaches gen~ through prepend."""
    gen = gen_params()
    sends = [i for i, b in boxes_by_id().items() if b.get("text") == "send ---param"]
    names = [re.fullmatch(r"prepend (\w+)", text_of(s)).group(1) for (s, _), (d, _) in lines() if d in sends]
    assert names and set(names) <= set(gen)
    direct = [text_of(s) for (s, _), (d, inl) in lines() if text_of(d) == "gen~" and text_of(s).startswith("prepend")]
    assert direct == ["prepend outGainDb"]


def test_bus_receivers():
    """---param reaches gen~, both views and the dim script; ---view the views, the dim script and the knob selection."""
    assert receivers(boxes_by_id(), "---param") == sorted([("route outGainDb", 0), ("mainView", 0), ("nodeStrip", 0), ("js ui_dim.js", 0)])
    assert receivers(boxes_by_id(), "---view") == sorted([("mainView", 0), ("nodeStrip", 0), ("js ui_dim.js", 0), ("js node_select.js", 0)])


def set_route(boxes, name):
    """Follow `receive ---set` -> route -> [* k] -> control for one name. Returns (control varname, scale)."""
    found = []
    for i, b in boxes.items():
        if b.get("text") != "receive ---set":
            continue
        for r, _ in targets(i):
            args = text_of(r).split()
            assert args[0] == "route", text_of(r)
            if name in args[1:]:
                for d, _ in targets(r, args[1:].index(name)):
                    scale = 1.0
                    if text_of(d).startswith("expr "):
                        (d, _), = targets(d)
                    mul = re.fullmatch(r"\* ([0-9.]+)", text_of(d))
                    if mul:
                        scale = float(mul.group(1))
                        (d, _), = targets(d)
                    found.append((boxes_by_id()[d].get("varname"), scale))
    assert len(found) == 1, "%s: routed to %s" % (name, found)
    return found[0]


def test_set_bus_routes_back_to_the_control():
    """Each settable name arrives at the control of the same scripting name, percent values multiplied by 100."""
    scales = {p["var"]: p.get("scale", 1.0) for p in TABLE + VIEW}
    boxes = boxes_by_id()
    for name in SETTABLE:
        control, scale = set_route(boxes, name)
        assert bus_name(control) == name, name
        assert abs(scale * scales[control] - 1.0) < 1e-12, name


def echo_expr(boxes, n):
    """Object text of the box between dial n<n>Q and its prepend."""
    (d, _), = targets(boxes["%d Q" % n]["id"])
    return text_of(d)


def set_expr(boxes, n):
    """Object text of the box between `route ... n<n>Width` and dial n<n>Q."""
    dial = boxes["%d Q" % n]["id"]
    (s,), = [[s] for (s, _), (d, _) in lines() if d == dial and text_of(s) != "outputvalue"]
    return text_of(s)


@pytest.mark.parametrize("n", range(1, 7))
def test_q_dial_sends_octaves(n):
    """Q 1.4142 = 1 oct, Q 0.6667 = 2 oct, Q 2.8710 = 0.5 oct, and the whole dial range follows the definition."""
    boxes = param_boxes()
    for q, octaves in ((1.4142, 1.0), (0.6667, 2.0), (2.8710, 0.5)):
        assert run_expr(echo_expr(boxes, n), q) == pytest.approx(octaves, abs=1e-4)
    for q in (Q_LO, 0.5, 1.0, 3.3, Q_HI):
        assert run_expr(echo_expr(boxes, n), q) == pytest.approx(q_to_oct(q), rel=1e-9)


@pytest.mark.parametrize("n", range(1, 7))
def test_octaves_from_the_view_set_q(n):
    """1 oct = Q 1.4142, 2 oct = Q 0.6667, 0.5 oct = Q 2.8710; oct -> Q -> oct returns the input."""
    boxes = param_boxes()
    for octaves, q in ((1.0, 1.4142), (2.0, 0.6667), (0.5, 2.8710)):
        assert run_expr(set_expr(boxes, n), octaves) == pytest.approx(q, abs=1e-4)
    for octaves in (0.26, 0.7, 1.2, 3.9):
        assert run_expr(set_expr(boxes, n), octaves) == pytest.approx(oct_to_q(octaves), rel=1e-9)
        assert run_expr(echo_expr(boxes, n), run_expr(set_expr(boxes, n), octaves)) == pytest.approx(octaves, rel=1e-9)


@pytest.mark.parametrize("n", range(1, 7))
def test_q_default_and_range_in_gen_units(n):
    """The dial default gives the gen~ default width; both ends of the dial stay inside the gen~ Param range."""
    default, lo, hi = gen_params()["n%dWidth" % n]
    boxes = param_boxes()
    v = valueof(boxes["%d Q" % n])
    assert run_expr(echo_expr(boxes, n), v["parameter_initial"][0]) == pytest.approx(default, abs=1e-4)
    assert lo <= run_expr(echo_expr(boxes, n), v["parameter_mmax"]) <= run_expr(echo_expr(boxes, n), v["parameter_mmin"]) <= hi


def test_q_mid_travel_and_info_text():
    """Mid travel sits near the geometric centre of the Q range; the info text says which way Q works."""
    for n in range(1, 7):
        box = param_boxes()["%d Q" % n]
        v = valueof(box)
        mid = Q_LO + (Q_HI - Q_LO) * 0.5 ** v["parameter_exponent"]
        assert mid == pytest.approx(math.sqrt(Q_LO * Q_HI), rel=0.05), n
        assert v["parameter_shortname"] == "%d Q" % n
        assert "Higher Q = narrower bell / steeper shelf" in box["annotation"], n


def test_view_box_outlets_and_buffers():
    """mainView: outlet 1 -> send ---set, outlet 2 -> the link opener, outlet 3 -> mute of the display pfft~; the buffers message names meta, FFT display and view."""
    view = next(b for b in boxes_by_id().values() if b.get("varname") == "mainView")
    assert view["numoutlets"] == 4
    assert [text_of(d) for d, _ in targets(view["id"], 3)] == ["pfft~ smothe_view_fft~ 8192 4"]
    assert [text_of(d) for d, _ in targets(view["id"], 1)] == ["send ---set"]
    assert [text_of(d) for d, _ in targets(view["id"], 2)] == ["js about_link.js"]
    assert [b["text"] for b in boxes_by_id().values() if b.get("text", "").startswith("buffers ")] == ["buffers ---meta ---fftdisp ---viewfft"]


def banks(patcher):
    """[(index, name, [longnames])] of the Push banks of a patcher, in page order."""
    table = patcher["parameters"]["parameterbanks"]
    assert sorted(table) == [str(i) for i in range(len(table))]
    return [(table[k]["index"], table[k]["name"], table[k]["parameters"]) for k in sorted(table, key=int)]


def automatable(boxes):
    """{longname: box} of the parameters Live can automate (visibility 0, "Automated")."""
    return {name: b for name, b in boxes.items() if valueof(b).get("parameter_invisible", 0) == 0}


def test_banks_names_and_contents():
    """Push banks: the specified pages, names and order of the eight encoders."""
    want = [
        ("Main", ["Smooth", "Spread", "Focus", "Space", "Space Width", "Space Focus", "Mix", "Output"]),
        ("Times + Limits", ["Attack", "Release", "Space Attack", "Space Release", "Max Cut", "Max Boost", "Range Low", "Range High"]),
    ]
    for a, b in ((1, 2), (3, 4), (5, 6)):
        want.append(("Nodes %d-%d" % (a, b), ["%d %s" % (n, k) for n in (a, b) for k in ("On", "Freq", "Amount", "Q")]))
    want.append(("Types", ["%d Type" % n for n in range(1, 7)] + ["Delta"]))
    assert banks(patch()) == [(i, name, params) for i, (name, params) in enumerate(want)]


def test_banks_hold_every_automatable_parameter_once():
    """Each automatable parameter is on exactly one page, at most 8 per page; view state and hidden ones are on none."""
    banked = [p for _i, _name, params in banks(patch()) for p in params]
    assert sorted(banked) == sorted(automatable(param_boxes()))
    assert max(len(params) for _i, _name, params in banks(patch())) <= 8
    assert not {"Selected Node", "Output View", "SC From", "SC Tap"} & set(banked)


def test_automatable_short_names_are_unique():
    """Push and automation lists show short names: no two automatable parameters may share one."""
    shorts = sorted(valueof(b)["parameter_shortname"] for b in automatable(param_boxes()).values())
    assert shorts == sorted(set(shorts))


def test_parameter_table_names_match_the_boxes():
    """The patcher-level parameter table carries the same long and short name as each parameter box."""
    table = patch()["parameters"]
    for name, b in param_boxes().items():
        assert table[b["id"]][:2] == [name, valueof(b)["parameter_shortname"]], name


def test_no_template_leftovers():
    """No CPU test boxes, no example dial, no print boxes."""
    texts = [b.get("text", "") for b in boxes_by_id().values()]
    assert not [t for t in texts if t.startswith(("cpuTest", "print")) or t in ("*~ 0", "*~ 0.")]
    assert not [t for t in texts if t.startswith("pfft~") and t not in ("pfft~ smothe_engine_fft~ 2048 4 0 1", "pfft~ smothe_view_fft~ 8192 4")]


def test_sidechain_menus_start_with_two_items():
    """A live.menu with a single enum item shows the number 0 instead of the item: the saved placeholders are two."""
    for name in ("SC From", "SC Tap"):
        v = valueof(param_boxes()[name])
        assert v["parameter_enum"] == ["-", "-"] and v["parameter_mmax"] == 1, name
