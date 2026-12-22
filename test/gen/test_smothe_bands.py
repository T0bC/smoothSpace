"""Analysis bank of gen/main.genexpr: band-pass + mean-square envelope per band for the main mid and the sidechain mid.
Expected values: smothe_dsp.analysis_bank / analyse (scipy lfilter, float64) and the band table of test/smothe_cases.json."""
import json

import numpy as np
import pytest

from smothe_gen import ROOT, B, K, make
from smothe_dsp import Cfg, _bank_sos, env_coeffs, analyse

CASES = json.loads((ROOT / "test" / "smothe_cases.json").read_text())


def stereo(n, seed):
    """Noise plus a tone with different content in L and R (so the mid is not either channel)."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) / 48000.0
    left = 0.1 * rng.standard_normal(n) + 0.2 * np.sin(2 * np.pi * 1000 * t)
    right = 0.05 * rng.standard_normal(n) + 0.1 * np.sin(2 * np.pi * 3000 * t)
    return np.stack([left, right], axis=1)


def levels_per_tick(g, x2, sc2, n):
    """Run n samples in tick-sized chunks and return the lvl / lvlSc Data after every tick (n // K, B)."""
    lv, ls = [], []
    for t in range(n // K):
        sl = slice(t * K, (t + 1) * K)
        g.run([x2[sl, 0], x2[sl, 1], sc2[sl, 0], sc2[sl, 1]])
        lv.append(list(g.data("lvl")))
        ls.append(list(g.data("lvlSc")))
    return np.array(lv), np.array(ls)


@pytest.mark.parametrize("fs", [48000, 44100, 96000])
def test_coefficients_match_prototype_at_each_sample_rate(fs):
    g = make(fs)
    g.run([], n=1)
    b, a = _bank_sos(Cfg(fs=float(fs)))
    assert np.allclose(g.data("bkB0"), b[:, 0], rtol=1e-12, atol=0)
    assert np.allclose(g.data("bkA1"), a[:, 1], rtol=1e-12, atol=0)
    assert np.allclose(g.data("bkA2"), a[:, 2], rtol=1e-12, atol=0)
    assert np.allclose(g.data("bkEA"), env_coeffs(Cfg(fs=float(fs))), rtol=1e-12, atol=0)


def test_coefficients_match_the_case_table():
    g = make(48000)
    g.run([], n=1)
    t = CASES["bands"]
    # the table is rounded to 9 significant decimals of the values, so rtol 1e-5 is far above its rounding
    assert np.allclose(g.data("bkB0"), t["bp_b0"], rtol=1e-5)
    assert np.allclose(g.data("bkA1"), t["bp_a1"], rtol=1e-5)
    assert np.allclose(g.data("bkA2"), t["bp_a2"], rtol=1e-5)
    assert np.allclose(g.data("bkEA"), t["env_a"], rtol=1e-5)
    assert np.allclose(g.data("fcD"), t["fc"], rtol=1e-4)


def test_sample_rate_change_recomputes_the_coefficients():
    g = make(48000)
    g.run([], n=1)
    before = list(g.data("bkA1"))
    g.sr = 96000.0
    g.ns["SR"] = g.ns["samplerate"] = 96000.0
    g.run([], n=1)
    _, a = _bank_sos(Cfg(fs=96000.0))
    assert np.allclose(g.data("bkA1"), a[:, 1], rtol=1e-12, atol=0)
    assert not np.allclose(before, g.data("bkA1"), rtol=1e-6)


def test_main_levels_follow_the_mid_bank_of_the_prototype():
    n = 2048
    x2 = stereo(n, 1)
    g = make(48000)
    lv, _ = levels_per_tick(g, x2, np.zeros((n, 2)), n)
    ref = analyse(x2, Cfg())
    # same recurrences in float64, only the summation order differs; 1e-6 dB is 1e-7 relative error
    assert lv.shape == ref.shape == (n // K, B)
    assert np.max(np.abs(lv - ref)) < 1e-6


def test_sidechain_levels_follow_the_prototype_when_the_bank_is_on():
    n = 1536
    x2, sc2 = stereo(n, 2), stereo(n, 3)[:, ::-1] * 0.5
    g = make(48000)
    g.set_param("scAnalyse", 1)
    lv, ls = levels_per_tick(g, x2, sc2, n)
    assert np.max(np.abs(lv - analyse(x2, Cfg()))) < 1e-6
    assert np.max(np.abs(ls - analyse(sc2, Cfg()))) < 1e-6


def test_sidechain_bank_follows_space_and_idles_otherwise():
    n = 1024
    x2, sc2 = stereo(n, 4), stereo(n, 5)
    idle = make(48000)
    _, ls = levels_per_tick(idle, x2, sc2, n)
    assert np.all(ls == -120.0)                        # prototype would report the real level:
    assert np.max(analyse(sc2, Cfg())) > -60.0
    on = make(48000)
    on.set_param("spaceAmt", 0.5)
    _, ls = levels_per_tick(on, x2, sc2, n)
    assert np.max(np.abs(ls - analyse(sc2, Cfg()))) < 1e-6


def test_detector_is_mid_antiphase_content_reads_silence():
    n = 512
    sig = stereo(n, 6)[:, 0]
    x2 = np.stack([sig, -sig], axis=1)
    g = make(48000)
    lv, _ = levels_per_tick(g, x2, np.zeros((n, 2)), n)
    assert np.all(lv == analyse(x2, Cfg()))
    assert np.all(lv == -120.0)


def test_44k_levels_follow_the_prototype():
    n = 1024
    x2 = stereo(n, 7)
    g = make(44100)
    lv, _ = levels_per_tick(g, x2, np.zeros((n, 2)), n)
    assert np.max(np.abs(lv - analyse(x2, Cfg(fs=44100.0)))) < 1e-6


def test_pfft_audio_passes_through_unchanged_at_smooth_zero():
    x2 = stereo(700, 8)
    g = make(48000)
    p2 = stereo(700, 9)                                            # the pfft~ audio (in5 / in6)
    g.set_param("smoothAmt", 0.0)
    zero = np.zeros(700)
    out = g.run([x2[:, 0], x2[:, 1], zero, zero, p2[:, 0], p2[:, 1]])
    assert np.array_equal(out[0], p2[:, 0]) and np.array_equal(out[1], p2[:, 1])
