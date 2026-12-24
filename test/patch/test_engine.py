"""Wiring of the FFT engine: the packed device, smothe_engine_fft~.maxpat (gen~ inside pfft~), its generated gen~ code,
the buffers, the init order and the Space Focus / Space Width mappings."""
import json
import re
import sys

import pytest

from test_wiring import BOXES, LINES, ROOT, box, dests, load

sys.path.insert(0, str(ROOT / "tools"))

import amxd  # noqa: E402

NAME = "smothe_engine_fft~.maxpat"
ENGINE = "pfft~ smothe_engine_fft~ 2048 4 0 1"


def sources(dst, inlet):
    return sorted(s for s, d in LINES if d == (dst, inlet))


def texts(pairs):
    return sorted(BOXES[i].get("text", BOXES[i].get("varname")) for i, _ in pairs)


class Sub:
    """The pfft~ subpatcher file."""

    def __init__(self):
        p = amxd.load_genpatcher(NAME)[0]["patcher"]
        self.boxes = {b["box"]["id"]: b["box"] for b in p["boxes"]}
        self.lines = [(tuple(l["patchline"]["source"]), tuple(l["patchline"]["destination"])) for l in p["lines"]]

    def id(self, text):
        (i,) = [i for i, b in self.boxes.items() if b.get("text") == text]
        return i

    def src(self, dst, inlet=0):
        return sorted((self.boxes[s].get("text"), o) for (s, o), d in self.lines if d == (dst, inlet))


def test_engine_pfft_takes_main_and_sidechain_mid_undelayed():
    load()
    pf, plugin, gen = box(ENGINE), box("plugin~ 1 2 3 4"), box("gen~")
    assert (BOXES[pf]["numinlets"], BOXES[pf]["numoutlets"]) == (3, 2)
    assert sources(pf, 0) == [(plugin, 0)] and sources(pf, 1) == [(plugin, 1)]
    ((half, out),) = sources(pf, 2)
    assert BOXES[half]["text"] == "*~ 0.5" and out == 0
    ((add, _),) = sources(half, 0)
    assert sources(add, 0) == [(plugin, 2)] and sources(add, 1) == [(plugin, 3)]
    assert sources(gen, 4) == [(pf, 0)] and sources(gen, 5) == [(pf, 1)]


def test_old_engine_boxes_and_buffers_are_gone():
    load()
    all_text = [b.get("text", "") for b in BOXES.values() if b.get("maxclass") != "comment"]
    for gone in ("smothe_fft~", "---spec", "---gains", "---binmap", "---notchdb", "specBuf", "gainsBuf", "binmapBuf", "notchBuf"):
        assert not [t for t in all_text if gone in t], gone
    assert box("buffer~ ---fftdisp @samps 1025 @chans 4")


def test_display_binding_message():
    load()
    msg = box("buffers ---meta ---fftdisp ---viewfft")
    assert (box(var="mainView"), 0) in dests(msg)


def test_subpatcher_signals():
    assert not amxd.load_genpatcher(NAME)[1]                  # the file is up to date
    s = Sub()
    gen = s.id("gen~")
    assert (s.boxes[gen]["numinlets"], s.boxes[gen]["numoutlets"]) == (7, 4)
    want = [("fftin~ 1", 0), ("fftin~ 1", 1), ("fftin~ 2", 0), ("fftin~ 2", 1), ("fftin~ 3", 0), ("fftin~ 3", 1),
            ("fftin~ 1", 2)]
    for inlet, src in enumerate(want):
        got = s.src(gen, inlet)
        assert src in got, (inlet, got)
        assert len(got) == (3 if inlet == 0 else 1)          # inlet 0 also takes params and buffer names
    for fftout, outs in (("fftout~ 1", (0, 1)), ("fftout~ 2", (2, 3))):
        assert [s.src(s.id(fftout), k) for k in (0, 1)] == [[("gen~", outs[0])], [("gen~", outs[1])]]


def test_subpatcher_messages():
    assert not amxd.load_genpatcher(NAME)[1]                  # the file is up to date
    s = Sub()
    gen = s.id("gen~")
    assert ("receive ---engine", 0) in s.src(gen, 0)
    assert ("route outGainDb", 1) in s.src(gen, 0)           # everything but the output gain
    assert s.src(s.id("route outGainDb")) == [("receive ---param", 0)]


def test_subpatcher_gen_code_is_generated_from_gen_folder():
    s = Sub()
    inner = s.boxes[s.id("gen~")]["patcher"]
    (code,) = [b["box"]["code"] for b in inner["boxes"] if b["box"]["maxclass"] == "codebox"]
    assert code == "// @include gen/fft_engine.genexpr\n" + amxd.expand_genexpr("gen/fft_engine.genexpr")
    assert inner["classnamespace"] == "dsp.gen"
    assert sorted(b["box"].get("text", "") for b in inner["boxes"] if b["box"].get("text", "").startswith(("in ", "out "))) \
        == ["in %d" % n for n in range(1, 8)] + ["out %d" % n for n in range(1, 5)]
    assert NAME in amxd.PROJECT["genpatchers"]
    assert amxd.stale_genpatchers() == []


def test_a_stale_genpatcher_is_reported_and_repaired(tmp_path, monkeypatch):
    patch = json.loads((ROOT / NAME).read_text())
    for _, b in amxd.iter_boxes(patch["patcher"]):
        if b.get("maxclass") == "codebox":
            b["code"] = "// @include gen/fft_engine.genexpr\nout1 = 0;"
    f = tmp_path / "x.maxpat"
    f.write_text(json.dumps(patch))
    monkeypatch.setitem(amxd.PROJECT, "genpatchers", [str(f)])
    assert amxd.stale_genpatchers() == [str(f)]
    amxd.expand_genpatchers()
    assert amxd.stale_genpatchers() == []


def test_outer_gen_runs_only_the_io_code():
    load()
    inner = BOXES[box("gen~")]["patcher"]
    (code,) = [b["box"]["code"] for b in inner["boxes"] if b["box"]["maxclass"] == "codebox"]
    assert code.startswith("// @include gen/io.genexpr\n")


def test_outer_gen_gets_only_the_output_gain():
    load()
    gen = box("gen~")
    routes = [s for s, _ in sources(gen, 0) if BOXES[s].get("text", "").startswith("prepend ")]
    assert len(routes) == 1 and BOXES[routes[0]]["text"] == "prepend outGainDb"
    ((route, out),) = sources(routes[0], 0)
    assert BOXES[route]["text"] == "route outGainDb" and out == 0
    assert texts(sources(route, 0)) == ["receive ---param"]
    assert "receive ---param" not in texts(sources(gen, 0))


def test_buffer_names_reach_both_gens():
    load()
    send = box("send ---engine")
    assert texts(sources(send, 0)) == ["dispBuf ---fftdisp", "metaBuf ---meta"]
    assert (box("gen~"), 0) in dests(box("metaBuf ---meta"))


def test_init_binds_buffers_first_then_resends_every_dsp_parameter():
    load()
    out = box("outputvalue")
    ((trig, outlet),) = sources(out, 0)
    assert BOXES[trig]["text"] == "t b b" and outlet == 0          # t fires right to left: outlet 0 is last
    assert sorted(d for d, _ in dests(trig, 1)) == sorted([box("metaBuf ---meta"), box("dispBuf ---fftdisp")])
    assert texts(sources(trig, 0)) == ["live.thisdevice"]
    want = {"smoothAmt", "spreadOct", "focusAmt", "attackMs", "releaseMs", "spaceAmt", "spaceAttackMs", "spaceReleaseMs",
            "spaceFocusAmt", "spaceWidthAmt", "maxCutDb", "maxBoostDb", "rangeLoHz", "rangeHiHz", "mixAmt", "outGainDb", "deltaOn"}
    want |= {"n%d%s" % (n, k) for n in range(1, 7) for k in ("On", "Type", "Freq", "Amt", "Q")}
    assert {BOXES[d].get("varname") for d, _ in dests(out)} == want


@pytest.mark.parametrize("value, lo, hi", [(100, 18, 12), (0, 48, 24), (50, 33, 18)])
def test_space_focus_mapping(value, lo, hi):
    load()
    dial = box(var="spaceFocusAmt")
    got = {}
    for d, _ in dests(dial):
        text = BOXES[d]["text"]
        assert text.startswith("expr ")
        ((pre, _),) = dests(d)
        (name,) = re.fullmatch(r"prepend (\w+)", BOXES[pre]["text"]).groups()
        assert texts(dests(pre)) == ["send ---param"]
        got[name] = eval(text[5:].replace("$f1", "(%r)" % float(value)))
    assert got == {"spaceLoDb": pytest.approx(lo), "spaceHiDb": pytest.approx(hi)}
    for name in got:
        assert re.search(r"Param %s\(" % name, (ROOT / "gen" / "fft_engine.genexpr").read_text())


@pytest.mark.parametrize("value, octaves", [(0, 0.0), (40, 0.1), (100, 0.25)])
def test_space_width_mapping(value, octaves):
    """0..100 % reaches the engine as 0..0.25 octaves per side."""
    load()
    dial = box(var="spaceWidthAmt")
    ((mul, _),) = dests(dial)
    (factor,) = re.fullmatch(r"\* ([0-9.]+)", BOXES[mul]["text"]).groups()
    ((pre, _),) = dests(mul)
    assert BOXES[pre]["text"] == "prepend spaceWidthOct"
    assert texts(dests(pre)) == ["send ---param"]
    assert value * float(factor) == pytest.approx(octaves)
