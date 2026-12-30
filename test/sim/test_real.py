"""Tests of the real-material study helpers (smothe_real): synthetic signals, expectations derived by hand."""
import numpy as np
import pytest
from scipy.io import wavfile

import smothe_bincurve as bc
import smothe_real as sr
from smothe_dsp import ar_filter, space_f

FS = 48000


def smooth3(t):
    return t * t * (3 - 2 * t)


def test_act_selfmax_ramps_between_the_two_distances_under_the_sidechain_maximum():
    Lsc = np.array([[-10.0, -19.0, -26.5, -34.0, -60.0]])            # 0, 9, 16.5, 24, 50 dB under the max
    L = np.full_like(Lsc, -20.0)
    a = sr.act_selfmax(Lsc, L, zero_db=24.0, full_db=9.0)
    assert np.allclose(a, [[1.0, 1.0, smooth3(0.5), 0.0, 0.0]])


def test_act_selfmax_stays_silent_below_the_absolute_gate():
    Lsc = np.full((1, 4), -100.0)                                    # loudest band of silence is still silence
    assert np.all(sr.act_selfmax(Lsc, np.full((1, 4), -20.0)) == 0.0)


def test_act_vsmain_ramps_on_the_sidechain_to_main_difference():
    L = np.full((1, 4), -30.0)
    Lsc = np.array([[-20.0, -24.0, -33.0, -45.0]])                   # +10, +6, -3, -15 dB
    a = sr.act_vsmain(Lsc, L, lo_db=-12.0, hi_db=6.0)
    assert np.allclose(a[0, [0, 1, 3]], [1.0, 1.0, 0.0])
    assert abs(a[0, 2] - smooth3(0.5) * smooth3(np.clip((-33 + 70) / 30, 0, 1))) < 1e-9   # times today's absolute gate


def test_space_bin_cuts_hit_only_the_region_of_a_sidechain_sine():
    n = np.arange(FS)
    sc = np.stack([0.5 * np.sin(2 * np.pi * 1500 * n / FS)] * 2, 1)
    main = np.random.default_rng(1).normal(0, 0.1, (FS, 2))
    r = sr.space_bins(sc, main, space=1.0, max_cut=12.0)
    f = np.arange(1025) * FS / 2048
    mid = r[len(r) // 2]
    assert abs(mid[64] - 12.0) < 0.1                                 # 1500 Hz = bin 64
    assert np.all(mid[(f < 1000) | (f > 2200)] < 0.05)


def test_resonances_finds_only_the_boosted_partial_of_a_harmonic_series():
    t = np.arange(2 * FS) / FS
    x = sum((4.0 if h == 7 else 1.0) / h * np.sin(2 * np.pi * 200 * h * t) for h in range(1, 20))
    found = sr.resonances(x * 0.1, min_db=6.0)
    assert len(found) == 1
    f, prom = found[0]
    assert abs(f - 1400) < 6 and abs(prom - 20 * np.log10(4)) < 1.0   # +12.04 dB over its neighbours


def test_loudness_of_a_full_scale_997_hz_sine_in_one_channel_is_minus_3_lkfs():
    t = np.arange(FS) / FS
    x = np.stack([np.sin(2 * np.pi * 997 * t), np.zeros(FS)], 1)
    assert abs(sr.loudness(x) - (-3.01)) < 0.05                      # ITU-R BS.1770 calibration point


def test_level_match_equalises_loudness_and_shares_one_peak_guard():
    t = np.arange(FS) / FS
    a = np.stack([np.sin(2 * np.pi * 997 * t)] * 2, 1)
    out = sr.level_match({'a': 0.9 * a, 'b': 0.2 * a}, ref='a', peak=0.5)
    assert np.isclose(np.abs(out['a']).max(), 0.5, atol=1e-6) and np.allclose(out['a'], out['b'])


def test_wav24_round_trip(tmp_path):
    x = np.array([[0.5, -0.25], [-1.0 + 2 ** -23, 0.0]])
    sr.write_wav24(tmp_path / 'a.wav', x)
    fs, y = wavfile.read(tmp_path / 'a.wav')
    assert fs == FS and np.allclose(y / 2 ** 31, x, atol=2 ** -23)
    import wave
    assert wave.open(str(tmp_path / 'a.wav')).getsampwidth() == 3


def test_band_loss_reports_the_attenuation_in_the_right_third_octave():
    t = np.arange(FS) / FS
    lo, hi = np.sin(2 * np.pi * 200 * t), np.sin(2 * np.pi * 3000 * t)
    a = np.stack([lo + hi] * 2, 1); b = np.stack([0.5 * lo + hi] * 2, 1)
    fc, pa = sr.third_oct(a); _, pb = sr.third_oct(b)
    d = 10 * np.log10(pa / pb)
    assert abs(d[np.argmin(np.abs(np.log2(fc / 200)))] - 6.02) < 0.1
    assert abs(d[np.argmin(np.abs(np.log2(fc / 3000)))]) < 0.1


def test_space_bins_compares_with_a_line_that_falls_3_db_per_octave():
    # bins 32 and 256 are 3 octaves apart: the upper sine 9 dB weaker lies on the line, 31.14 dB weaker 22.14 under it
    t = np.arange(FS) / FS
    main = np.random.default_rng(1).normal(0, 0.1, (FS, 2))
    for upper, want in ((-15.0, 12.0), (-37.14, 6.0)):
        x = sum(10 ** (db / 20) * np.sin(2 * np.pi * k * FS / 2048 * t + k) for k, db in ((32, -6.0), (256, upper)))
        r = sr.space_bins(np.stack([x, x], 1), main, max_cut=12.0, zero_db=28.2, full_db=16.08)[60]
        assert abs(r[32] - 12.0) < 0.01 and abs(r[256] - want) < 0.01


def test_space_bins_searches_the_loudest_level_inside_the_range_only():
    t = np.arange(FS) / FS
    main = np.random.default_rng(1).normal(0, 0.1, (FS, 2))
    x = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((55.0, 0.5), (1000.0, 10 ** (-39 / 20))))
    sc = np.stack([x, x], 1)
    k = round(1000 * 2048 / FS)
    assert sr.space_bins(sc, main, zero_db=12.0, full_db=6.0)[60, k] == 0.0
    r = sr.space_bins(sc, main, zero_db=12.0, full_db=6.0, range_lo=300.0)[60]
    assert abs(r[k] - 12.0) < 0.01 and np.all(r[:13] == 0.0)          # bin 12 = 281 Hz lies under the line
    empty = sr.space_bins(sc, main, range_lo=990.0, range_hi=1000.0)
    assert np.all(empty == 0.0)


# ---------------------------------------------------------------- smothe_dsp
def test_ar_filter_attack_and_release_are_exact_one_poles():
    K, fs = 32, 48000.0
    r = np.zeros((40, 1)); r[:20] = 1.0
    out = ar_filter(r, att_ms=2.0, rel_ms=10.0, K=K, fs=fs)
    aa = 1 - np.exp(-K / (fs * 0.002)); ar = 1 - np.exp(-K / (fs * 0.010))
    n = np.arange(1, 21)
    assert out[:20, 0] == pytest.approx(1 - (1 - aa) ** n)
    peak = out[19, 0]
    m = np.arange(1, 21)
    assert out[20:, 0] == pytest.approx(peak * (1 - ar) ** m)


def test_ar_filter_boost_side_uses_attack_when_magnitude_grows():
    K, fs = 32, 48000.0
    r = np.zeros((5, 1)); r[:] = -2.0
    out = ar_filter(r, att_ms=1.0, rel_ms=500.0, K=K, fs=fs)
    aa = 1 - np.exp(-K / (fs * 0.001))
    assert out[0, 0] == pytest.approx(-2.0 * aa)


def test_space_f_is_smoothstep_of_absolute_sidechain_level_gated_by_main_presence():
    f = lambda sc, m: space_f(np.array([sc]), np.array([m]))[0]
    assert f(-40.0, -40.0) == 1.0                                            # sidechain well above the -70..-40 dB ramp
    assert f(-70.0, -40.0) == 0.0 and f(-90.0, -40.0) == 0.0
    assert f(-55.0, -40.0) == pytest.approx(0.5)                             # t = 0.5 -> smoothstep 0.5
    assert f(-62.5, -40.0) == pytest.approx(0.25 ** 2 * (3 - 0.5))           # t = 0.25
    assert f(-40.0, -100.0) == 0.0                                           # main silent in that band: nothing to cut
    assert f(-40.0, -77.5) == pytest.approx(0.5)                             # presence ramp -85..-70 dB: half way
    assert f(-40.0, -10.0) == 1.0                                            # loud main does not reduce the cut
