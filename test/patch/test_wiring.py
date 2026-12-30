"""Patchlines of the packed device around the views and the small logic scripts: buffers message, node strip buses and
colours, info icon click to the browser, update dot, node selection to the dials, latency report and sidechain state."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from amxd import read_amxd  # noqa: E402

BOXES, LINES = {}, []


def load():
    """Fills BOXES / LINES from the packed device."""
    patch = json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]
    BOXES.clear()
    BOXES.update({b["box"]["id"]: b["box"] for b in patch["boxes"]})
    LINES[:] = [(tuple(l["patchline"]["source"]), tuple(l["patchline"]["destination"])) for l in patch["lines"]]


def box(text=None, var=None):
    """The single box with this text / varname."""
    found = [i for i, b in BOXES.items() if (b.get("text") == text if var is None else b.get("varname") == var)]
    assert len(found) == 1, (text or var, found)
    return found[0]


def dests(src, outlet=0):
    return [d for s, d in LINES if s == (src, outlet)]


def into(dst, inlet=0):
    return [BOXES[s[0]].get("text", BOXES[s[0]].get("varname")) for s, d in LINES if d == (dst, inlet)]


def reaches(src, outlet, dst, hops=4):
    """True if a wire path leads from this outlet to the box."""
    for d, _ in dests(src, outlet):
        if d == dst:
            return True
        if hops and any(reaches(d, o, dst, hops - 1) for o in range(BOXES[d].get("numoutlets", 0))):
            return True
    return False


def test_buffers_message_has_three_names():
    load()
    msg = box("buffers ---meta ---fftdisp ---viewfft")
    assert (box(var="mainView"), 0) in dests(msg)
    assert reaches(box("loadbang"), 0, box(var="mainView"))


def test_strip_buses():
    load()
    strip = box(var="nodeStrip")
    assert sorted(into(strip)).count("receive ---param") == 1 and "receive ---view" in into(strip)
    assert [BOXES[d].get("text") for d, _ in dests(strip, 1)] == ["send ---set"]


def test_strip_colour_loop_and_theme_at_load():
    load()
    strip = box(var="nodeStrip")
    (colors, _), = dests(strip, 0)
    assert BOXES[colors]["text"] == "live.colors" and colors != dests(box(var="mainView"), 0)[0][0]
    assert dests(colors, 0) == [(strip, 0)]
    (theme, _), = dests(colors, 1)
    assert BOXES[theme]["text"] == "theme" and dests(theme) == [(strip, 0)]
    assert (theme, 0) in dests(box("t b b b b b b"), 1)


def test_info_click_opens_the_browser():
    load()
    link = box("js about_link.js")
    assert dests(box(var="mainView"), 2) == [(link, 0)]
    (msg, _), = dests(link, 0)
    assert BOXES[msg]["maxclass"] == "message" and BOXES[msg]["text"] == "; max launchbrowser $1"


def test_update_result_reaches_the_link_and_the_display():
    load()
    link, check = box("js about_link.js"), box("js update_check.js")
    assert dests(check, 0) == [(link, 0)]
    assert dests(link, 1) == [(box(var="mainView"), 0)]


def test_selected_node_drives_the_dials():
    load()
    sel = box("js node_select.js")
    assert "receive ---view" in into(sel)
    (tp, _), = dests(sel, 0)
    assert BOXES[tp]["text"] == "thispatcher"
    assert reaches(box("live.thisdevice"), 0, sel)


def test_latency_report_reads_the_signal_vector_without_readout():
    load()
    latency = box("js latency.js")
    assert BOXES[latency]["numoutlets"] == 0 and dests(latency, 0) == []
    assert sorted(into(latency)) == ["meta ---meta", "prepend vector", "ready"]
    assert reaches(box("loadbang"), 0, latency)
    state, prepend = box("dspstate~"), box("prepend vector")
    assert [(s, d) for s, d in LINES if d[0] == prepend] == [((state, 2), (prepend, 0))]  # outlet 2 = signal vector
    assert reaches(box("live.thisdevice"), 0, state)
    ready = box("ready")                                       # Live accepts the latency attribute only from here on
    assert [(s, d) for s, d in LINES if d[0] == ready] == [((box("t b b"), 0), (ready, 0))]
    assert reaches(box("live.thisdevice"), 0, ready) and not reaches(box("loadbang"), 0, ready)
    assert [b for b in BOXES.values() if b.get("varname") == "latencyText"] == []
    assert [b for b in BOXES.values() if b.get("text") == "prepend samplerate"] == []


def test_sidechain_state_and_selection_reach_ui_dim():
    load()
    dim = box("js ui_dim.js")
    assert (dim, 0) in dests(box("js sc_routing.js"), 2)
    assert sorted(into(dim)).count("receive ---view") == 1


def test_clear_message_empties_the_sidechain_menus():
    load()
    clear = box("clear")
    assert BOXES[clear]["maxclass"] == "message" and not BOXES[clear].get("presentation")
    assert dests(clear) == [(box("js sc_routing.js"), 0)]
    assert into(clear) == []
