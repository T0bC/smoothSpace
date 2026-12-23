"""Wiring of smothe_fft~.maxpat (the pfft~ patch): the patch file is parsed and its signal graph is evaluated bin by bin with numpy
(fftin~ / fftout~ / index~ / +~ -~ *~ / dbtoa~ semantics from the Max refpages), reading the buffers ---binmap and ---gains as the real
gen~ core wrote them. Expected values: the prototype's per-bin interpolation (smothe_dsp.bin_gains_db) and 10^(-G / 20) (formula).
Pfft~ itself cannot run offline: what is checked is that the boxes and patchlines compute the specified gain on real and imag of
both channels, and that no reduction is exactly gain 1."""
import json

import numpy as np
import pytest

from smothe_gen import ROOT, B, K, make
from smothe_dsp import Cfg, bin_gains_db

BINS = 1024
PATCH = json.loads((ROOT / "smothe_fft~.maxpat").read_text())["patcher"]


def core_tables(sr=48000):
    """---binmap (lower, fraction) written by the real gen~ core."""
    g = make(sr)
    g.set_buffer("binmapBuf", [[0.0] * BINS, [0.0] * BINS])
    g.run([], n=2 * K)
    return np.array(g.buffer("binmapBuf", 0)), np.array(g.buffer("binmapBuf", 1))


class Graph:
    """Evaluator of the pfft~ patch: every box of the file, its patchlines and the signal each outlet carries over the bins."""

    def __init__(self, patcher, buffers, fft_in):
        self.box = {b["box"]["id"]: b["box"] for b in patcher["boxes"]}
        self.src = {}
        for ln in patcher["lines"]:
            s, d = ln["patchline"]["source"], ln["patchline"]["destination"]
            self.src.setdefault((d[0], d[1]), []).append(tuple(s))
        self.buffers, self.fft_in, self.cache = buffers, fft_in, {}

    def inlet(self, box_id, k, default):
        """Sum of the signals wired to inlet k (the argument value when nothing is wired)."""
        srcs = self.src.get((box_id, k), [])
        if not srcs:
            return default
        return sum(self.out(s, o) for s, o in srcs)

    def out(self, box_id, outlet):
        """Signal at an outlet of a box (cached)."""
        key = (box_id, outlet)
        if key in self.cache:
            return self.cache[key]
        b = self.box[box_id]
        t = b["text"].split()
        arg = float(t[1]) if len(t) > 1 and t[0] in ("+~", "-~", "*~") else 0.0
        if t[0] == "fftin~":
            v = self.fft_in[int(t[1])][outlet]
        elif t[0] == "index~":
            idx = self.inlet(box_id, 0, 0.0).astype(int)
            ch = int(t[2]) if len(t) > 2 else 1
            buf = self.buffers[t[1]][ch - 1]
            v = np.where((idx >= 0) & (idx < len(buf)), buf[np.clip(idx, 0, len(buf) - 1)], 0.0) if outlet == 0 else None
        elif t[0] == "sig~":
            v = np.full(len(self.fft_in[1][0]), float(t[1]))
        elif t[0] == "+~":
            v = self.inlet(box_id, 0, 0.0) + self.inlet(box_id, 1, arg)
        elif t[0] == "-~":
            v = self.inlet(box_id, 0, 0.0) - self.inlet(box_id, 1, arg)
        elif t[0] == "*~":
            v = self.inlet(box_id, 0, 0.0) * self.inlet(box_id, 1, arg)
        elif t[0] == "dbtoa~":
            v = 10.0 ** (self.inlet(box_id, 0, 0.0) / 20.0)
        else:
            raise AssertionError("unsupported box " + b["text"])
        self.cache[key] = v
        return v

    def fftout(self, n):
        """(real, imag) wired into the fftout~ n box."""
        bid = [i for i, b in self.box.items() if b["text"] == f"fftout~ {n}"][0]
        return self.inlet(bid, 0, 0.0), self.inlet(bid, 1, 0.0)


def run_patch(reductions, sr=48000, notch=None, delta=0.0):
    """Evaluate the patch for random FFT frames of both channels with ---gains = `reductions` (dB, 60 values), the core's ---binmap,
    ---notchdb = `notch` (dB per bin, default none) and the Delta flag `delta` in ---meta frame 9."""
    lo, fr = core_tables(sr)
    rng = np.random.default_rng(2)
    frames = {c: (rng.standard_normal(BINS), rng.standard_normal(BINS), np.arange(BINS, dtype=float)) for c in (1, 2)}
    gains = [list(reductions) + [0.0] * 6, [0.0] * (B + 6)]
    nd = np.zeros(BINS) if notch is None else np.asarray(notch, float)
    meta = np.zeros(16)
    meta[9] = delta
    g = Graph(PATCH, {"---binmap": [lo, fr], "---gains": [np.array(gains[0]), np.array(gains[1])], "---notchdb": [nd],
                      "---meta": [meta]}, frames)
    return frames, g


def test_each_bin_gets_the_interpolated_reduction_as_one_linear_gain_on_real_and_imag_of_both_channels():
    rng = np.random.default_rng(5)
    r = np.clip(rng.normal(3.0, 3.0, B), -6.0, 12.0)
    frames, g = run_patch(r)
    want = 10.0 ** (-bin_gains_db(r[None, :], Cfg())[0, :BINS] / 20.0)
    assert np.max(np.abs(want - 1.0)) > 0.1                                   # the test signal really cuts and boosts
    for ch in (1, 2):
        re, im = g.fftout(ch)
        assert np.max(np.abs(re - frames[ch][0] * want)) < 1e-6
        assert np.max(np.abs(im - frames[ch][1] * want)) < 1e-6


def test_a_single_band_cut_shapes_the_two_bin_neighbourhoods_linearly_in_db():
    r = np.zeros(B)
    r[30] = 8.0
    frames, g = run_patch(r)
    re, _ = g.fftout(1)
    gain_db = -20 * np.log10(np.abs(re / frames[1][0]))
    u = np.log(np.maximum(np.arange(BINS) * 48000 / 2048, 1e-3) / 20.0) / np.log(1000.0) * B - 0.5
    want = 8.0 * np.clip(1 - np.abs(u - 30), 0, 1)
    assert np.max(np.abs(gain_db - want)) < 1e-4
    assert np.max(np.abs(bin_gains_db(r[None, :], Cfg())[0, :BINS] - want)) < 1e-9          # the prototype agrees with the formula
    assert gain_db.max() > 6.5 and (gain_db == 0.0).sum() > 900


def test_no_reduction_is_gain_one_exactly():
    frames, g = run_patch(np.zeros(B))
    assert not bin_gains_db(np.zeros((1, B)), Cfg()).any()                                 # the prototype's cut is 0 dB everywhere too
    for ch in (1, 2):
        re, im = g.fftout(ch)
        assert np.array_equal(re, frames[ch][0]) and np.array_equal(im, frames[ch][1])



def test_notch_depth_per_bin_adds_to_the_band_reduction_in_db():
    rng = np.random.default_rng(8)
    r = np.clip(rng.normal(2.0, 3.0, B), -6.0, 12.0)
    nd = np.zeros(BINS)
    nd[100:140] = 9.0 * rng.random(40)                                       # a sparse notch region, as the core writes it
    frames, g = run_patch(r, notch=nd)
    want_db = bin_gains_db(r[None, :], Cfg())[0, :BINS] + nd
    want = 10.0 ** (-want_db / 20.0)
    assert np.max(np.abs(want - 10.0 ** (-bin_gains_db(r[None, :], Cfg())[0, :BINS] / 20.0))) > 0.05      # the notch really changes the gain
    for ch in (1, 2):
        re, im = g.fftout(ch)
        assert np.max(np.abs(re - frames[ch][0] * want)) < 1e-6
        assert np.max(np.abs(im - frames[ch][1] * want)) < 1e-6


def test_a_notch_alone_cuts_only_its_bins_and_zero_notch_changes_nothing():
    assert not bin_gains_db(np.zeros((1, B)), Cfg()).any()                    # no band reduction: the notch is the only cut
    frames, g = run_patch(np.zeros(B), notch=np.where(np.arange(BINS) == 300, 6.0, 0.0))
    re, _ = g.fftout(1)
    ratio = re / frames[1][0]
    assert abs(ratio[300] - 10.0 ** (-6.0 / 20.0)) < 1e-9
    assert np.all(np.delete(ratio, 300) == 1.0)


def test_delta_outputs_one_minus_the_gain_on_real_and_imag_of_both_channels():
    rng = np.random.default_rng(5)
    r = np.clip(rng.normal(3.0, 3.0, B), -6.0, 12.0)
    nd = np.zeros(BINS)
    nd[200:230] = 7.0
    frames, g = run_patch(r, notch=nd, delta=1.0)
    gain = 10.0 ** (-(bin_gains_db(r[None, :], Cfg())[0, :BINS] + nd) / 20.0)
    assert gain.min() < 0.5 and gain.max() > 1.2                              # cuts and boosts: 1 - g is negative where g > 1
    for ch in (1, 2):
        re, im = g.fftout(ch)
        assert np.max(np.abs(re - frames[ch][0] * (1.0 - gain))) < 1e-6
        assert np.max(np.abs(im - frames[ch][1] * (1.0 - gain))) < 1e-6


def test_delta_off_equals_the_plain_gain_bit_exactly_and_delta_of_no_cut_is_silence():
    rng = np.random.default_rng(6)
    r = np.clip(rng.normal(3.0, 3.0, B), -6.0, 12.0)
    frames, off = run_patch(r, delta=0.0)
    gain = off.out("obj-21", 0)                                               # the dbtoa~ output = the plain gain of the patch
    assert np.max(np.abs(gain - 10.0 ** (-bin_gains_db(r[None, :], Cfg())[0, :BINS] / 20.0))) < 1e-9
    re, _ = off.fftout(1)
    assert np.array_equal(re, frames[1][0] * gain)                            # d = 0: (1 - 2 d) g + d = g, bit exact
    frames, silent = run_patch(np.zeros(B), delta=1.0)
    for ch in (1, 2):
        re, im = silent.fftout(ch)
        assert not re.any() and not im.any()
