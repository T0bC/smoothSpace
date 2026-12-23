"""Wiring of the display-only spectrum FFT: the buffer ---viewfft, the pfft~ smothe_view_fft~ fed by the mid of the undelayed
main and sidechain inputs, and smothe_view_fft~.maxpat itself (magnitude of fftin~ k written to channel k at the bin index,
no audio output). Read from the packed device and the pfft~ patch file."""
import json

from test_wiring import BOXES, LINES, ROOT, box, dests, load

VIEW = "pfft~ smothe_view_fft~ 8192 4"


def sources(dst, inlet):
    """(box id, outlet) of every cord into an inlet."""
    return sorted(s for s, d in LINES if d == (dst, inlet))


def test_buffer():
    load()
    assert box("buffer~ ---viewfft @samps 4096 @chans 2")


def test_taps_are_the_mid_of_the_gen_analysis_inputs():
    load()
    view, gen, plugin = box(VIEW), box("gen~"), box("plugin~ 1 2 3 4")
    for inlet, pair in ((0, (0, 1)), (1, (2, 3))):
        ((half, out),) = sources(view, inlet)
        assert BOXES[half]["text"] == "*~ 0.5" and out == 0
        ((add, _),) = sources(half, 0)
        assert BOXES[add]["text"] == "+~"
        assert sources(add, 0) == [(plugin, pair[0])] and sources(add, 1) == [(plugin, pair[1])]
        for k in pair:
            assert (plugin, k) in sources(gen, k)          # inlet 0 also takes the messages
            assert [s for s, _ in sources(gen, k) if s == plugin] == [plugin]


def test_view_pfft_has_no_outputs_and_audio_path_is_unchanged():
    load()
    view = box(VIEW)
    assert BOXES[view]["numoutlets"] == 0 and not [1 for s, _ in LINES if s[0] == view]
    audio, gen, plugin = box("pfft~ smothe_engine_fft~ 2048 4 0 1"), box("gen~"), box("plugin~ 1 2 3 4")
    assert sources(audio, 0) == [(plugin, 0)] and sources(audio, 1) == [(plugin, 1)]
    assert sources(gen, 4) == [(audio, 0)] and sources(gen, 5) == [(audio, 1)]
    assert [d for d, _ in dests(gen, 0)] == [box("plugout~")]


def test_pfft_patch_writes_magnitude_at_bin_index():
    load()
    name = BOXES[box(VIEW)]["text"].split()[1]
    patch = json.loads((ROOT / (name + ".maxpat")).read_text())["patcher"]
    boxes = {b["box"]["id"]: b["box"] for b in patch["boxes"]}
    lines = {(tuple(l["patchline"]["source"]), tuple(l["patchline"]["destination"])) for l in patch["lines"]}
    ids = {b.get("text"): i for i, b in boxes.items()}
    want = set()
    for ch in (1, 2):
        fin, pol, poke = ids["fftin~ %d" % ch], None, ids["poke~ ---viewfft %d" % ch]
        (pol,) = [d[0] for s, d in lines if s == (fin, 0)]
        assert boxes[pol]["text"] == "cartopol~"
        want |= {((fin, 0), (pol, 0)), ((fin, 1), (pol, 1)), ((pol, 0), (poke, 0)), ((fin, 2), (poke, 1))}
    assert lines == want
    assert not [t for t in ids if t and t.startswith(("fftout~", "out"))]
