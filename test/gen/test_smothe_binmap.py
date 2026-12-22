"""Buffer binmapBuf of gen/main.genexpr (the per-bin table the pfft~ apply stage reads): 1024 frames x 2 channels, frame k =
bin k of the 2048-point FFT, channel 0 = lower band index, channel 1 = fraction, so that lower + fraction = the fractional
band index u_k = clamp(ln(f_k / 20) / ln(1000) * 60 - 0.5, 0, 59), f_k = k * fs / N, and the interpolation partner is
lower + 1. Expected values: the prototype's bin_map (smothe_dsp) and the case table test/smothe_cases.json."""
import json

import numpy as np
import pytest

from smothe_gen import ROOT, B, K, make
from smothe_dsp import Cfg, bin_map

CASES = json.loads((ROOT / "test" / "smothe_cases.json").read_text())["binmap"]
BINS = 1024


def written(sr, bound=True):
    """Run the shipped program for two control ticks at sample rate `sr` and return (g, lower, fraction)."""
    g = make(sr)
    if bound:
        g.set_buffer("binmapBuf", [[-1.0] * BINS, [-1.0] * BINS])
    g.run([], n=2 * K)
    return g, np.array(g.buffer("binmapBuf", 0)), np.array(g.buffer("binmapBuf", 1))


@pytest.mark.parametrize("sr", [48000, 44100, 96000])
def test_lower_plus_fraction_is_the_prototype_band_index(sr):
    _, lo, fr = written(sr)
    ref = bin_map(Cfg(fs=float(sr)))[:BINS]
    assert np.max(np.abs(lo + fr - ref)) < 1e-9
    assert np.all(lo == np.floor(lo)) and lo.min() >= 0 and lo.max() <= B - 2     # a whole lower index with a partner above
    assert fr.min() >= 0.0 and fr.max() <= 1.0


def test_values_match_the_case_table_at_48k_and_44k1():
    _, lo, fr = written(48000)
    assert np.max(np.abs(lo + fr - np.array(CASES["u"][:BINS]))) < 6e-6          # table is rounded to 5 decimals
    _, lo, fr = written(44100)
    assert np.max(np.abs((lo + fr)[:64] - np.array(CASES["u_44100_first64"]))) < 6e-6


def test_edges_dc_clamps_to_the_first_band_and_the_top_bins_to_the_last_centre():
    _, lo, fr = written(48000)
    assert (lo[0], fr[0]) == (0.0, 0.0)                                           # DC: u = 0
    assert (lo[-1], fr[-1]) == (B - 2.0, 1.0)                                     # above the last centre: u = 59
    k = 43
    f = k * 48000 / 2048
    u = np.log(f / 20.0) / np.log(1000.0) * B - 0.5
    assert lo[k] == np.floor(u) and fr[k] == pytest.approx(u - np.floor(u), abs=1e-12)


def test_table_follows_a_sample_rate_change_and_is_not_rewritten_otherwise():
    g, lo, fr = written(48000)
    assert np.max(np.abs(lo + fr - bin_map(Cfg(fs=48000.0))[:BINS])) < 1e-9
    g.buffer("binmapBuf", 0)[5] = 123.0                                           # a later tick must not rewrite it
    g.run([], n=4 * K)
    assert g.buffer("binmapBuf", 0)[5] == 123.0
    g.ns["SR"] = 44100.0                                                          # the host changes the rate
    g.run([], n=2 * K)
    ref = bin_map(Cfg(fs=44100.0))[:BINS]
    assert np.max(np.abs(np.array(g.buffer("binmapBuf", 0)) + np.array(g.buffer("binmapBuf", 1)) - ref)) < 1e-9


def test_binding_after_the_first_ticks_still_fills_the_table():
    g = make(48000)
    g.run([], n=3 * K)                                                            # buffer not bound yet: writes ignored
    g.set_buffer("binmapBuf", [[-1.0] * BINS, [-1.0] * BINS])
    g.run([], n=2 * K)
    lo = np.array(g.buffer("binmapBuf", 0))
    fr = np.array(g.buffer("binmapBuf", 1))
    assert np.max(np.abs(lo + fr - bin_map(Cfg())[:BINS])) < 1e-9
