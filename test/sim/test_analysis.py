"""Tests for the analysis bank, the detector input and the control chain (reductions, combine, range, control_run)."""
import numpy as np
import pytest
from scipy import signal

from smothe_dsp import (Cfg, Node, Params, band_centres, analysis_bank, detector_input, analyse, reductions,
                        range_mask, combine, control_run, knee)

CFG = Cfg()
FS = CFG.fs
FC = band_centres(CFG)


def _sine(f, n, amp=1.0):
    return amp * np.sin(2 * np.pi * f * np.arange(n) / FS)


def test_bank_sine_at_band_centre_reads_minus_3_db_and_skirt_matches_band_pass_response():
    x = _sine(FC[30], 48000)
    L = analysis_bank(x, CFG)
    assert L.shape == (48000 // CFG.K, 60)
    assert L[-1, 30] == pytest.approx(10 * np.log10(0.5), abs=0.4)
    # independent RBJ band-pass magnitude of band 31 at fc[30]
    bw = CFG.q_fac * np.log2(1000.0) / 60
    Q = 1 / (2 * np.sinh(np.log(2) / 2 * bw))
    w0 = 2 * np.pi * FC[31] / FS; al = np.sin(w0) / (2 * Q)
    _, h = signal.freqz([al, 0, -al], [1 + al, -2 * np.cos(w0), 1 - al], worN=[FC[30]], fs=FS)
    assert L[-1, 31] == pytest.approx(10 * np.log10(0.5) + 20 * np.log10(abs(h[0])), abs=0.5)


def test_bank_white_noise_rises_half_db_per_band():
    x = np.random.default_rng(1).standard_normal(96000)
    L = analysis_bank(x, CFG)
    m = L[len(L) // 3:].mean(axis=0)
    slope = np.polyfit(np.arange(20, 56), m[20:56], 1)[0]
    assert slope == pytest.approx(10 * np.log10(1000 ** (1 / 60)), abs=0.04)   # bandwidth ~ f: 0.5 dB / band


def test_bank_silence_is_floor():
    assert np.all(analysis_bank(np.zeros(3200), CFG) == pytest.approx(-120.0))


def test_detector_mid_cancels_antiphase_and_smax_picks_louder_sample():
    x = np.array([[1.0, -1.0], [2.0, -2.0]])
    assert np.all(detector_input(x, 'mid') == 0)
    s = np.array([[1.0, -2.0], [-3.0, 1.0], [2.0, -5.0]])
    assert detector_input(s, 'smax').tolist() == [-2.0, -3.0, -5.0]
    assert detector_input(s, 'mid').tolist() == [-0.5, -1.0, -1.5]


def test_analyse_modes_agree_for_mono_and_split_for_antiphase():
    n = np.random.default_rng(2).standard_normal(48000)
    mono = np.stack([n, n], 1)
    Ls = {m: analyse(mono, Cfg(detector=m)) for m in ('mid', 'power', 'lvlmax')}
    assert np.allclose(Ls['mid'], Ls['power'], atol=1e-6) and np.allclose(Ls['mid'], Ls['lvlmax'], atol=1e-6)
    anti = np.stack([n, -n], 1)
    assert analyse(anti, Cfg(detector='mid')).max() == pytest.approx(-120.0)
    assert analyse(anti, Cfg(detector='power'))[-1, 30] > -40
    # power = mean of the channel mean-squares: left loud, right silent -> 3 dB below the left alone
    lr = np.stack([n, 0 * n], 1)
    d = analyse(lr, Cfg(detector='lvlmax'))[-1] - analyse(lr, Cfg(detector='power'))[-1]
    assert d == pytest.approx(10 * np.log10(2), abs=1e-6)


def _spike(T=3, band=30, level=12.0):
    L = np.full((T, 60), -40.0); L[:, band] += level
    return L


def test_reductions_spike_cut_equals_knee_of_overshoot_and_boost_is_clamped():
    prm = Params(smooth=1.0, focus=0.0, nodes=[])
    r = reductions(_spike(), np.full((3, 60), -120.0), CFG, prm)
    assert r['r_smooth'][0, 30] == pytest.approx(float(knee(12.0, 1.5)))      # reference at the spike = -40 exactly
    assert r['r_smooth'][0, 10] == 0.0                                          # flat region: no overshoot
    assert r['w'][30] == 1.0
    rb = reductions(_spike(), np.full((3, 60), -120.0), CFG, Params(smooth=-1.0, focus=0.0, nodes=[]))
    assert rb['r_smooth'][0, 30] == pytest.approx(-6.0)                         # Max Boost 6
    rc = reductions(_spike(level=40.0), np.full((3, 60), -120.0), CFG, Params(smooth=1.0, focus=0.0, nodes=[]))
    assert rc['r_smooth'][0, 30] == pytest.approx(12.0)                         # Max Cut 12


def test_reductions_node_weight_scales_smooth_cut():
    nodes = [Node(True, 'bell', FC[30], -0.5, 1.0)]
    r = reductions(_spike(), np.full((3, 60), -120.0), CFG, Params(smooth=1.0, focus=0.0, nodes=nodes))
    assert r['w'][30] == pytest.approx(0.5)
    assert r['r_smooth'][0, 30] == pytest.approx(0.5 * float(knee(12.0, 1.5)))


def test_reductions_space_scales_with_amount_and_max_cut():
    L = np.full((2, 60), -40.0); Lsc = np.full((2, 60), -120.0); Lsc[:, 5] = -10.0             # sidechain 30 dB over the main in band 5
    r = reductions(L, Lsc, CFG, Params(smooth=0.0, space=0.5, max_cut=12.0, nodes=[]))
    assert r['r_space'][0, 5] == pytest.approx(0.5 * 12.0)
    assert r['r_space'][0, 6] == 0.0
    assert np.all(r['r_smooth'] == 0.0)


def test_range_mask_keeps_only_band_centres_inside():
    m = range_mask(CFG, 100.0, 5000.0)
    assert m.dtype == bool
    assert np.array_equal(m, (FC >= 100.0) & (FC <= 5000.0))


def test_combine_sums_clips_and_mixes():
    prm = Params(max_cut=12.0, max_boost=6.0, mix=1.0)
    a = np.array([[10.0, -10.0, 3.0]]); b = np.array([[10.0, -10.0, 4.0]])
    assert combine(a, b, prm).tolist() == [[12.0, -6.0, 7.0]]
    assert combine(a, b, Params(max_cut=12.0, max_boost=6.0, mix=2.0)).tolist() == [[24.0, -12.0, 14.0]]
    assert combine(a, b, Params(max_cut=12.0, max_boost=6.0, mix=0.0)).tolist() == [[0.0, 0.0, 0.0]]


def test_control_run_settles_to_smooth_times_overshoot_and_respects_range():
    L = _spike(T=600)
    prm = Params(smooth=0.5, focus=0.0, nodes=[], range_lo=20.0, range_hi=20000.0)
    out = control_run(L, np.full_like(L, -120.0), CFG, prm)
    assert out['r'][-1, 30] == pytest.approx(0.5 * float(knee(12.0, 1.5)), abs=1e-3)
    assert out['r'][0, 30] < out['r'][-1, 30]                                   # attack ramp
    prm2 = Params(smooth=0.5, focus=0.0, nodes=[], range_lo=2000.0, range_hi=20000.0)
    assert np.all(control_run(L, np.full_like(L, -120.0), CFG, prm2)['r'] == 0.0)   # band 30 (~700 Hz) outside the range


def test_bank_tick_m_reads_the_envelope_at_the_last_sample_of_block_m():
    x = np.zeros(20 * CFG.K); x[10 * CFG.K - 1] = 1.0           # impulse on the last sample of block 9
    L = analysis_bank(x, CFG)
    assert np.all(L[:9] == -120.0)
    assert L[9, 30] > -100.0                                      # block 9 already sees it
