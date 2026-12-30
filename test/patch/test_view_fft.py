"""Wiring of the display-only spectrum FFT: the buffer ---viewfft, the pfft~ smothe_view_fft~ fed by the undelayed main and
sidechain left and right, and smothe_view_fft~.maxpat itself (gen~ with gen/view_power.genexpr, main written to channel 1
and sidechain to channel 2 at the bin index, no audio output). Read from the packed device and the pfft~ patch file."""
import json
import sys

from test_wiring import BOXES, LINES, ROOT, box, dests, load

sys.path.insert(0, str(ROOT / "tools"))

import amxd  # noqa: E402

VIEW = "pfft~ smothe_view_fft~ 8192 4"
NAME = "smothe_view_fft~.maxpat"


def sources(dst, inlet):
    """(box id, outlet) of every cord into an inlet."""
    return sorted(s for s, d in LINES if d == (dst, inlet))


def test_buffer():
    load()
    assert box("buffer~ ---viewfft @samps 4096 @chans 2")


def test_pfft_takes_main_and_sidechain_left_and_right_undelayed():
    load()
    view, plugin = box(VIEW), box("plugin~ 1 2 3 4")
    assert (BOXES[view]["numinlets"], BOXES[view]["numoutlets"]) == (4, 0)
    for k in range(4):
        assert [s for s in sources(view, k) if s[0] == plugin] == [(plugin, k)], k
        assert [s for s in sources(view, k) if s[0] != plugin] == ([(box(var="mainView"), 3)] if k == 0 else []), k


def test_no_mid_taps_in_front_of_either_pfft():
    load()
    pffts = {i for i, b in BOXES.items() if b.get("text", "").startswith("pfft~ ")}
    assert len(pffts) == 2
    feeding = {BOXES[s[0]]["text"] for s, d in LINES if d[0] in pffts and BOXES[s[0]].get("outlettype", [""])[0] == "signal"}
    assert feeding == {"plugin~ 1 2 3 4"}
    assert not [b for b in BOXES.values() if b.get("text") in ("+~", "*~ 0.5")]


def test_main_view_outlet_3_mutes_only_the_view_pfft():
    load()
    view, main = box(VIEW), box(var="mainView")
    assert dests(main, 3) == [(view, 0)]
    non_signal = [(s, d) for s, d in LINES if d[0] == view and BOXES[s[0]].get("outlettype", [""] * 9)[s[1]] != "signal"]
    assert non_signal == [((main, 3), (view, 0))]


def test_view_pfft_has_no_outputs_and_audio_path_is_unchanged():
    load()
    view = box(VIEW)
    assert not [1 for s, _ in LINES if s[0] == view]
    audio, gen, plugin = box("pfft~ smothe_engine_fft~ 2048 4 0 1"), box("gen~"), box("plugin~ 1 2 3 4")
    assert sources(audio, 0) == [(plugin, 0)] and sources(audio, 1) == [(plugin, 1)]
    assert sources(gen, 4) == [(audio, 0)] and sources(gen, 5) == [(audio, 1)]
    assert [d for d, _ in dests(gen, 0)] == [box("plugout~")]


def parts(patch):
    boxes = {b["box"]["id"]: b["box"] for b in patch["boxes"]}
    lines = [(tuple(l["patchline"]["source"]), tuple(l["patchline"]["destination"])) for l in patch["lines"]]
    return boxes, lines


def by_text(boxes, text):
    (i,) = [i for i, b in boxes.items() if b.get("text") == text]
    return i


def test_pfft_patch_writes_both_power_sums_at_the_bin_index():
    load()
    assert BOXES[box(VIEW)]["text"].split()[1] + ".maxpat" == NAME
    boxes, lines = parts(json.loads((ROOT / NAME).read_text())["patcher"])
    gen = by_text(boxes, "gen~")
    fins = [by_text(boxes, "fftin~ %d" % k) for k in (1, 2, 3, 4)]
    pokes = [by_text(boxes, "poke~ ---viewfft %d" % k) for k in (1, 2)]
    want = [((fin, part), (gen, 2 * k + part)) for k, fin in enumerate(fins) for part in (0, 1)]
    want += [((gen, k), (poke, 0)) for k, poke in enumerate(pokes)]
    want += [((fins[0], 2), (poke, 1)) for poke in pokes]
    assert sorted(lines) == sorted(want)
    assert (boxes[gen]["numinlets"], boxes[gen]["numoutlets"]) == (8, 2)
    texts = [b.get("text", "") for b in boxes.values()]
    assert not [t for t in texts if t.startswith(("fftout~", "out ", "cartopol~"))]


def test_pfft_patch_gen_code_is_generated_from_gen_folder():
    boxes, _ = parts(json.loads((ROOT / NAME).read_text())["patcher"])
    inner = boxes[by_text(boxes, "gen~")]["patcher"]
    assert inner["classnamespace"] == "dsp.gen"
    sub, lines = parts(inner)
    (code_id,) = [i for i, b in sub.items() if b["maxclass"] == "codebox"]
    assert sub[code_id]["code"] == "// @include gen/view_power.genexpr\n" + amxd.expand_genexpr("gen/view_power.genexpr")
    assert (sub[code_id]["numinlets"], sub[code_id]["numoutlets"]) == (8, 2)
    want = [((by_text(sub, "in %d" % k), 0), (code_id, k - 1)) for k in range(1, 9)]
    want += [((code_id, k - 1), (by_text(sub, "out %d" % k), 0)) for k in (1, 2)]
    assert sorted(lines) == sorted(want)
    assert NAME in amxd.PROJECT["genpatchers"]
    assert amxd.stale_genpatchers() == []
