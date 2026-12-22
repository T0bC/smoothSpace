"""Unit tests for the band-domain control math (bands, node weights, knee, smoothing, reference, A/R, Space f, bells).
Expected values come from closed formulas or direct loops written independently of the implementation."""
import numpy as np
import pytest
from scipy import signal

from smothe_dsp import (Cfg, Node, band_centres, band_index, node_weights, knee, smoothing_matrix,
                        reference_curve, ar_filter, space_f, peaking_coeffs)

CFG = Cfg()
OCT_B = np.log2(1000.0) / 60.0  # octaves per band at B = 60, 20 Hz..20 kHz


def test_band_centres_are_geometric_and_span_20_to_20k():
    fc = band_centres(CFG)
    assert fc.shape == (60,)
    assert np.allclose(fc[1:] / fc[:-1], 1000.0 ** (1 / 60))
    assert fc[0] == pytest.approx(20.0 * 1000.0 ** (0.5 / 60))
    assert fc[-1] == pytest.approx(20000.0 / 1000.0 ** (0.5 / 60))


def test_band_index_inverts_centres_and_edges_are_half_band():
    fc = band_centres(CFG)
    assert np.allclose(band_index(fc, CFG), np.arange(60))
    assert band_index(20.0, CFG) == pytest.approx(-0.5)
    assert band_index(20000.0, CFG) == pytest.approx(59.5)


def test_bell_node_weight_matches_gaussian_in_octaves():
    n = Node(True, 'bell', 1000.0, -0.5, 1.0)
    w = node_weights([n], np.array([1000.0, 1000.0 * 2 ** 0.5, 100000.0]))
    assert w[0] == pytest.approx(0.5)
    assert w[1] == pytest.approx(1 - 0.5 * np.exp(-0.5))   # d = 0.5 oct, sigma = width / 2 = 0.5 oct
    assert w[2] == pytest.approx(1.0, abs=1e-9)


def test_low_shelf_node_weight_is_half_at_node_and_full_far_below():
    n = Node(True, 'low', 100.0, -1.0, 1.0)
    w = node_weights([n], np.array([10.0, 100.0, 1000.0]))
    assert w == pytest.approx([0.0, 0.5, 1.0], abs=1e-9)


def test_high_shelf_node_weight_mirrors_low_shelf():
    n = Node(True, 'high', 10000.0, -1.0, 2.0)
    w = node_weights([n], np.array([100.0, 10000.0, 20000.0, 40000.0]))
    t = np.clip(1.0 / 2.0 + 0.5, 0, 1)                      # d = 1 oct at 20 kHz, width 2
    s = t * t * (3 - 2 * t)
    assert w == pytest.approx([1.0, 0.5, 1 - s, 0.0], abs=1e-9)


def test_node_weights_clamp_to_0_2_and_ignore_off_nodes():
    a = Node(True, 'bell', 1000.0, 1.0, 1.0)
    b = Node(True, 'bell', 1000.0, 1.0, 1.0)
    off = Node(False, 'bell', 1000.0, -1.0, 1.0)
    w = node_weights([a, b, off], np.array([1000.0]))
    assert w[0] == pytest.approx(2.0)
    w = node_weights([Node(True, 'bell', 1000.0, -1.0, 1.0), Node(True, 'bell', 1000.0, -1.0, 1.0)], np.array([1000.0]))
    assert w[0] == 0.0


def test_knee_zero_quadratic_linear():
    thr = 1.5
    assert knee(np.array(-2.0), thr) == 0.0
    assert knee(np.array(0.0), thr) == 0.0
    assert knee(np.array(1.5), thr) == pytest.approx(1.5 ** 2 / (2 * 3.0))   # (e^2) / (2 * knee), knee = 2 thr
    assert knee(np.array(3.0), thr) == pytest.approx(1.5)                    # joins the line e - thr
    assert knee(np.array(10.0), thr) == pytest.approx(8.5)


def _gauss_rows(B, sigma_oct, excl):
    W = np.zeros((B, B))
    for i in range(B):
        for j in range(B):
            if abs(i - j) <= excl:
                continue
            W[i, j] = np.exp(-0.5 * ((i - j) * OCT_B / sigma_oct) ** 2)
        W[i] /= W[i].sum()
    return W


def test_smoothing_matrix_is_normalised_gaussian_with_excluded_centre():
    M = smoothing_matrix(CFG, spread_oct=1.0, excl=1)
    assert np.allclose(M.sum(axis=1), 1.0)
    assert np.allclose(M, _gauss_rows(60, 0.5, 1))                         # sigma = Spread / 2
    assert np.all(M[30, 29:32] == 0.0)
    assert M[0, 0] == 0.0 and M[0].sum() == pytest.approx(1.0)              # edge row renormalised


def test_smoothing_matrix_excl_minus_one_keeps_centre():
    M = smoothing_matrix(CFG, spread_oct=1.0, excl=-1)
    assert np.allclose(M, _gauss_rows(60, 0.5, -1))
    assert M[30, 30] == M[30].max()


def test_reference_flat_ramp_and_spike():
    flat = np.full(60, -40.0)
    for f in (0.0, 1.0):
        assert reference_curve(flat, CFG, 1.0, f) == pytest.approx(flat)
    ramp = -80.0 + 0.5 * np.arange(60)
    S = reference_curve(ramp, CFG, 1.0, 0.0)
    assert S[30] == pytest.approx(ramp[30], abs=1e-9)                       # symmetric kernel, excluded centre
    L = flat.copy(); L[30] += 12.0
    for f in (0.0, 1.0):
        assert reference_curve(L, CFG, 1.0, f)[30] == pytest.approx(-40.0, abs=1e-9)  # own peak not in its reference
    # neighbour at distance 3: independent loop for the mean and the soft top
    W = _gauss_rows(60, 0.5, 1)
    mean33 = W[33] @ L
    top33 = np.log(W[33] @ np.exp(CFG.top_p * L)) / CFG.top_p
    assert reference_curve(L, CFG, 1.0, 0.0)[33] == pytest.approx(mean33)
    assert reference_curve(L, CFG, 1.0, 1.0)[33] == pytest.approx(top33)
    assert reference_curve(L, CFG, 1.0, 0.5)[33] == pytest.approx(0.5 * (mean33 + top33))
    assert top33 > mean33


def test_reference_accepts_time_axis():
    L = np.tile(-80.0 + 0.5 * np.arange(60), (5, 1))
    S = reference_curve(L, CFG, 1.0, 0.3)
    assert S.shape == (5, 60)
    assert S[2] == pytest.approx(reference_curve(L[2], CFG, 1.0, 0.3))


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


def test_peaking_coeffs_hit_gain_at_centre_and_zero_db_is_identity():
    fs = 48000.0
    for f0, g, bw in [(100.0, -9.0, 0.17), (1000.0, 6.0, 0.5), (15000.0, -12.0, 0.17)]:
        b, a = peaking_coeffs(f0, g, bw, fs)
        _, h = signal.freqz(b, a, worN=[f0], fs=fs)
        assert 20 * np.log10(abs(h[0])) == pytest.approx(g, abs=1e-6)
        _, h = signal.freqz(b, a, worN=[f0 * 8 if f0 < 2000 else f0 / 8], fs=fs)
        assert abs(20 * np.log10(abs(h[0]))) < 0.5
    b, a = peaking_coeffs(1000.0, 0.0, 0.17, fs)
    assert np.array_equal(b, a)


def test_peaking_coeffs_bandwidth_is_octave_width_at_half_gain():
    fs = 96000.0
    b, a = peaking_coeffs(1000.0, 12.0, 1.0, fs)                            # RBJ BW in octaves: half-gain points 1 oct apart
    f = np.geomspace(500, 2000, 4001)
    _, h = signal.freqz(b, a, worN=f, fs=fs)
    db = 20 * np.log10(abs(h))
    half = f[db >= 6.0]
    assert np.log2(half[-1] / half[0]) == pytest.approx(1.0, abs=0.03)



def test_space_release_default_is_100_ms_so_a_cut_recovers_within_a_short_phrase_gap():
    """Space is lead-over-pad unmasking: after the lead stops, the pad must be back within ~300 ms."""
    from smothe_dsp import Params
    p = Params()
    assert p.space_release_ms == 100.0
    ticks_on, ticks_off = 200, int(0.3 * CFG.fs / CFG.K)
    target = np.r_[np.full(ticks_on, 6.0), np.zeros(ticks_off)][:, None]
    out = ar_filter(target, p.space_attack_ms, p.space_release_ms, CFG.K, CFG.fs)
    assert out[ticks_on - 1, 0] == pytest.approx(6.0, abs=0.01)                  # cut fully engaged
    expected_left = 6.0 * np.exp(-0.3 / (p.space_release_ms * 1e-3))              # one-pole decay over 300 ms
    assert out[-1, 0] == pytest.approx(expected_left, rel=0.05)
    assert out[-1, 0] < 0.3
