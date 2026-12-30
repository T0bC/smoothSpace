"""The complete patch cord list of the packed device (all cords that do not belong to a parameter's echo / write-back chain)
and of the engine pfft~ file, the per-device (---) names of everything shared by name, and a few box settings the device
depends on. A lost or stray cord usually breaks the device silently, so the lists are exact."""
import json
from collections import Counter

from test_wiring import BOXES, LINES, ROOT, load

from amxd import load_genpatcher, read_amxd

ENGINE = "pfft~ smothe_engine_fft~ 2048 4 0 1"
VIEW = "pfft~ smothe_view_fft~ 8192 4"
FILES = ("smothe_engine_fft~.maxpat", "smothe_view_fft~.maxpat")

DEVICE_CORDS = [
    # audio path: main left / right (0, 1) and sidechain left / right (2, 3) dry into gen~ and into the engine FFT
    "plugin~ 1 2 3 4:0 -> gen~:0", "plugin~ 1 2 3 4:1 -> gen~:1",
    "plugin~ 1 2 3 4:2 -> gen~:2", "plugin~ 1 2 3 4:3 -> gen~:3",
    f"plugin~ 1 2 3 4:0 -> {ENGINE}:0", f"plugin~ 1 2 3 4:1 -> {ENGINE}:1",
    f"plugin~ 1 2 3 4:2 -> {ENGINE}:2", f"plugin~ 1 2 3 4:3 -> {ENGINE}:3",
    f"{ENGINE}:0 -> gen~:4", f"{ENGINE}:1 -> gen~:5",                  # processed left / right
    "gen~:0 -> plugout~:0", "gen~:1 -> plugout~:1",                    # output left / right
    # display FFT: the same four signals; the main view can mute it
    f"plugin~ 1 2 3 4:0 -> {VIEW}:0", f"plugin~ 1 2 3 4:1 -> {VIEW}:1",
    f"plugin~ 1 2 3 4:2 -> {VIEW}:2", f"plugin~ 1 2 3 4:3 -> {VIEW}:3",
    f"mainView:3 -> {VIEW}:0",
    # output gain is the only parameter of the outer gen~
    "receive ---param:0 -> route outGainDb:0", "route outGainDb:0 -> prepend outGainDb:0", "prepend outGainDb:0 -> gen~:0",
    # load triggers (right to left): buffer for the engine, meta, buffer names, meta buffer of gen~, theme, display clock
    "loadbang:0 -> t b b b b b b:0",
    "t b b b b b b:5 -> dispBuf ---fftdisp:0", "t b b b b b b:4 -> meta ---meta:0", "t b b b b b b:3 -> metaBuf ---meta:0",
    "t b b b b b b:2 -> buffers ---meta ---fftdisp ---viewfft:0", "t b b b b b b:1 -> theme[mainView]:0",
    "t b b b b b b:1 -> theme[nodeStrip]:0", "t b b b b b b:0 -> qmetro 33:0",
    "buffers ---meta ---fftdisp ---viewfft:0 -> mainView:0", "qmetro 33:0 -> mainView:0",
    "metaBuf ---meta:0 -> gen~:0", "metaBuf ---meta:0 -> send ---engine:0", "dispBuf ---fftdisp:0 -> send ---engine:0",
    "meta ---meta:0 -> js latency.js:0",                               # latency report
    # signal vector size (dspstate~ outlet 2) for the latency report; also asked when the device is ready
    "t b b:0 -> dspstate~:0", "dspstate~:2 -> prepend vector:0", "prepend vector:0 -> js latency.js:0",
    # the latency attribute is written only once the device is ready
    "t b b:0 -> ready:0", "ready:0 -> js latency.js:0",
    # device ready: bind the buffers first, then resend every parameter
    "live.thisdevice:0 -> t b b:0", "t b b:1 -> metaBuf ---meta:0", "t b b:1 -> dispBuf ---fftdisp:0",
    "t b b:0 -> outputvalue:0",
    # device ready: sidechain menus, node selection, dimming, update check
    "live.thisdevice:0 -> t b b b b:0", "live.thisdevice:1 -> js ui_dim.js:1",
    "t b b b b:3 -> js ui_dim.js:2", "t b b b b:2 -> js node_select.js:0",
    "t b b b b:1 -> check:0", "t b b b b:0 -> js sc_routing.js:0",
    # sidechain menus
    "scType:0 -> type $1:0", "scChannel:0 -> channel $1:0",
    "clear:0 -> js sc_routing.js:0", "type $1:0 -> js sc_routing.js:0", "channel $1:0 -> js sc_routing.js:0",
    "js sc_routing.js:0 -> scType:0", "js sc_routing.js:1 -> scChannel:0", "js sc_routing.js:2 -> js ui_dim.js:0",
    # update check and info link
    "check:0 -> js update_check.js:0", "js update_check.js:1 -> qmetro 2000:0", "qmetro 2000:0 -> poll:0",
    "poll:0 -> js update_check.js:0", "js update_check.js:0 -> js about_link.js:0", "js about_link.js:1 -> mainView:0",
    "mainView:2 -> js about_link.js:0", "js about_link.js:0 -> ; max launchbrowser $1:0",
    # views: parameter and view state in, writes back out
    "receive ---param:0 -> mainView:0", "receive ---view:0 -> mainView:0", "mainView:1 -> send ---set:0",
    "receive ---param:0 -> nodeStrip:0", "receive ---view:0 -> nodeStrip:0", "nodeStrip:1 -> send ---set:0",
    # selected node shows its dials; dimming of unused controls
    "receive ---view:0 -> js node_select.js:0", "js node_select.js:0 -> thispatcher:0",
    "receive ---param:0 -> js ui_dim.js:0", "receive ---view:0 -> js ui_dim.js:0", "js ui_dim.js:1 -> thispatcher:0",
    # colours: each consumer asks its own live.colors, a theme change asks again
    "mainView:0 -> live.colors[mainView]:0", "live.colors[mainView]:0 -> mainView:0",
    "live.colors[mainView]:1 -> theme[mainView]:0", "theme[mainView]:0 -> mainView:0",
    "nodeStrip:0 -> live.colors[nodeStrip]:0", "live.colors[nodeStrip]:0 -> nodeStrip:0",
    "live.colors[nodeStrip]:1 -> theme[nodeStrip]:0", "theme[nodeStrip]:0 -> nodeStrip:0",
    "js ui_dim.js:0 -> live.colors[js ui_dim.js]:0", "live.colors[js ui_dim.js]:0 -> js ui_dim.js:2",
    "live.colors[js ui_dim.js]:1 -> js ui_dim.js:2",
]

ENGINE_CORDS = [
    # spectra: real / imaginary of the four inputs and the bin index
    "fftin~ 1:0 -> gen~:0", "fftin~ 1:1 -> gen~:1", "fftin~ 2:0 -> gen~:2", "fftin~ 2:1 -> gen~:3",
    "fftin~ 3:0 -> gen~:4", "fftin~ 3:1 -> gen~:5", "fftin~ 4:0 -> gen~:6", "fftin~ 4:1 -> gen~:7", "fftin~ 1:2 -> gen~:8",
    # parameters (all but the output gain) and buffer names
    "receive ---param:0 -> route outGainDb:0", "route outGainDb:1 -> gen~:0", "receive ---engine:0 -> gen~:0",
    # processed spectra, left and right
    "gen~:0 -> fftout~ 1:0", "gen~:1 -> fftout~ 1:1", "gen~:2 -> fftout~ 2:0", "gen~:3 -> fftout~ 2:1",
]

# objects whose first argument is a name shared across patchers
NAMED = {"buffer~", "send", "s", "receive", "r", "send~", "receive~", "poke~", "peek~", "index~", "play~", "groove~",
         "record~", "wave~", "info~", "buffer", "pattr", "value", "v", "table", "coll", "dict"}


def patcher():
    """Top patcher of the packed device."""
    return json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]


def every_box():
    """All boxes of the device and of both pfft~ files (top level of each)."""
    load()
    return list(BOXES.values()) + [b["box"] for f in FILES for b in load_genpatcher(f)[0]["patcher"]["boxes"]]


def label(i):
    """Name of a box without its id: varname or object text; the repeated colour boxes carry the box they serve."""
    b = BOXES[i]
    name = b.get("varname") or b.get("text", b["maxclass"])
    if name == "live.colors":
        name += "[%s]" % "+".join(sorted(label(s[0]) for s, d in LINES if d == (i, 0)))
    elif name == "theme":
        name += "[%s]" % "+".join(sorted(label(d[0]) for s, d in LINES if s == (i, 0)))
    return name


def parameter_cords():
    """Cords of the parameter chains: control -> [scaling ->] prepend -> send, receive ---set -> route -> [scaling ->]
    control, and outputvalue -> control. Their content is checked with the parameters."""
    text = {i: b.get("text", "") for i, b in BOXES.items()}
    param = {i for i, b in BOXES.items() if b.get("parameter_enable") == 1}
    step = {i for i, t in text.items() if t.split(" ")[0] in ("expr", "*", "prepend")}
    sends = {i for i, t in text.items() if t in ("send ---param", "send ---view")}
    routes = {d[0] for s, d in LINES if text[s[0]] == "receive ---set" and text[d[0]].startswith("route ")}
    chain, frontier = set(), param
    while frontier:
        frontier = {d[0] for s, d in LINES if s[0] in frontier and d[0] in step} - chain
        chain |= frontier
    back = {d[0] for s, d in LINES if s[0] in routes and d[0] in step}
    out = []
    for s, d in LINES:
        a, b = s[0], d[0]
        if ((a in param | chain and b in chain) or (a in chain and b in sends)
                or (text[a] == "receive ---set" and b in routes) or (a in routes and b in back | param)
                or (a in back and b in param) or (text[a] == "outputvalue" and b in param)):
            out.append((s, d))
    return set(out)


def differences(cords, expected):
    """Readable lists of missing and extra cords."""
    have, want = Counter(cords), Counter(expected)
    return "missing: %s\nextra: %s" % (sorted((want - have).elements()), sorted((have - want).elements()))


def test_device_cords_are_exactly_the_listed_ones():
    """Every non-parameter cord of the packed device, no more and no less."""
    load()
    skip = parameter_cords()
    cords = ["%s:%d -> %s:%d" % (label(s[0]), s[1], label(d[0]), d[1]) for s, d in LINES if (s, d) not in skip]
    assert Counter(cords) == Counter(DEVICE_CORDS), differences(cords, DEVICE_CORDS)


def test_engine_pfft_file_cords_are_exactly_the_listed_ones():
    """Every cord at the top level of the engine pfft~ file (the view pfft~ file is listed with the display FFT)."""
    p = load_genpatcher(FILES[0])[0]["patcher"]
    text = {b["box"]["id"]: b["box"].get("text") for b in p["boxes"]}
    cords = ["%s:%d -> %s:%d" % (text[s], o, text[d], i)
             for (s, o), (d, i) in ((l["patchline"]["source"], l["patchline"]["destination"]) for l in p["lines"])]
    assert Counter(cords) == Counter(ENGINE_CORDS), differences(cords, ENGINE_CORDS)


def test_shared_names_are_local_to_the_device():
    """Buffers, sends and receives start with --- so two instances of the device never share data, also inside pfft~."""
    load()
    named = [(b["text"], b["text"].split()[1]) for b in every_box()
             if b.get("maxclass") == "newobj" and b.get("text", "").split(" ")[0] in NAMED]
    assert {n for _, n in named} == {"---meta", "---fftdisp", "---viewfft", "---param", "---view", "---set", "---engine"}
    assert [t for t, n in named if not n.startswith("---")] == []


def test_messages_name_the_local_buffers():
    """Message boxes that hand a buffer name to a script or gen~ use the --- name; none sends to a global receiver."""
    load()
    messages = [b["text"] for b in every_box() if b.get("maxclass") == "message"]
    args = [(m, a) for m in messages for a in m.split()[1:] if a.lstrip("-") in ("meta", "fftdisp", "viewfft")]
    assert len(args) == 6, args                       # buffers (3 names), metaBuf, dispBuf, meta
    assert [m for m, a in args if not a.startswith("---")] == []
    assert [m for m in messages if ";" in m] == ["; max launchbrowser $1"]


def test_clock_intervals():
    """The display redraws every 33 ms, the update check polls every 2 s."""
    load()
    assert sorted(b["text"] for b in BOXES.values() if b.get("text", "").startswith(("qmetro", "metro"))) \
        == ["qmetro 2000", "qmetro 33"]


def test_meta_buffer_size():
    """16 samples, 1 channel: input peaks 0..3 (gen~ io), sample rate 4, latency 8 (latency.js)."""
    load()
    assert [b["text"] for b in BOXES.values() if b.get("text", "").startswith("buffer~ ---meta")] \
        == ["buffer~ ---meta @samps 16 @chans 1"]


def test_device_opens_in_presentation():
    """Without this Live shows the patching layout."""
    assert patcher().get("openinpresentation") == 1


def test_views_take_clicks():
    """Both drawn views are operated with the mouse."""
    load()
    views = [b for b in BOXES.values() if b["maxclass"] == "v8ui"]
    assert sorted(b["varname"] for b in views) == ["mainView", "nodeStrip"]
    assert [b["varname"] for b in views if b.get("ignoreclick")] == []


def test_triggers_send_bangs_only():
    """The three load sequences are triggers of bangs, one outlet per step."""
    load()
    triggers = [b for b in BOXES.values() if b.get("text", "").split(" ")[0] in ("t", "trigger")]
    assert sorted(b["text"] for b in triggers) == ["t b b", "t b b b b", "t b b b b b b"]
    for b in triggers:
        assert b["outlettype"] == ["bang"] * (len(b["text"].split()) - 1), b["text"]
