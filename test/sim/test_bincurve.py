"""Tests of the per-bin threshold study (smooth_bincurve): expectations derived by hand from the formulas."""
import numpy as np
import pytest

import smooth_bincurve as bc
from smooth_dsp import Node, node_weights, knee


def test_detail_power_is_3_tap_1_2_1():
    p = np.zeros(9); p[4] = 8.0
    d = bc.detail_power(p)
    assert np.allclose(d[3:6], [2.0, 4.0, 2.0]) and d.sum() == 8.0


def test_levels_full_scale_sine_is_0_db():
    n = np.arange(bc.N)
    x = 0.5 * np.sin(2 * np.pi * 100 * n / bc.N)                   # bin centred, -6.02 dBFS
    X = np.fft.rfft(x * bc.window(bc.N))
    assert abs(bc.levels_db(np.abs(X) ** 2, bc.N)[100] - 20 * np.log10(0.5)) < 0.01


def test_env_grid_holds_a_peak_across_its_window_and_not_beyond():
    L = np.full(1025, -100.0); L[200] = -10.0                        # 4687.5 Hz
    E = bc.env_grid(L, floor_db=200.0)
    fg = bc.grid_hz()
    half = np.maximum(fg * (2 ** (1 / 6) - 1), 60.0)
    inside = np.abs(fg - 4687.5) < half - bc.DF
    outside = np.abs(fg - 4687.5) > half + bc.DF
    assert np.all(E[inside] == -10.0) and np.all(E[outside] == -100.0) and inside.sum() >= 3


def test_env_grid_floor_is_relative_to_the_maximum():
    L = np.full(1025, -200.0); L[200] = -10.0
    assert bc.env_grid(L, floor_db=40.0).min() == -50.0


def test_reference_flat_and_slope_are_reproduced():
    for focus in (0.0, 0.5):
        assert np.allclose(bc.reference(np.full(120, -30.0), 1.0, focus), -30.0)
    slope = -0.25 * np.arange(120)                                   # -3 dB / oct
    assert np.allclose(bc.reference(slope, 1.0, 0.0, clip_db=None)[40:80], slope[40:80])


def test_reference_has_no_dip_under_a_peak_and_the_clip_limits_its_rise():
    E = np.full(120, -30.0); E[58:63] = -18.0
    S = bc.reference(E, 1.0, 0.5, clip_db=None)
    Sc = bc.reference(E, 1.0, 0.5, clip_db=3.0)
    assert S.min() >= -30.0 - 1e-9 and int(np.argmax(S)) == 60
    # first pass mean at the peak: -30 + 12 * (weight of the 5 raised points, sigma = 6 grid steps)
    share = np.exp(-0.5 * (np.arange(-2, 3) / 6) ** 2).sum() / (np.sqrt(2 * np.pi) * 6)
    limit = -30 + 12 * share + 3.0                                   # clip level: no reference value can exceed it
    assert Sc.min() >= -30.0 - 1e-9 and Sc.max() <= limit + 0.05 and Sc[60] < S[60] - 2


def test_cut_uses_the_lagged_frame():
    L = np.full((4, 1025), -100.0); L[2:, 100] = 0.0                 # onset in frame 2
    S = np.full((4, 1025), -20.0)
    r0 = bc.cuts(L, S, smooth=1.0, lag=0, attack_ms=0.001, release_ms=0.001)
    r1 = bc.cuts(L, S, smooth=1.0, lag=1, attack_ms=0.001, release_ms=0.001)
    assert r0[2, 100] == 12.0 and r1[2, 100] == 0.0 and r1[3, 100] == 12.0
    assert r0[2, 99] == 12.0 and r0[2, 101] == 12.0 and r0[2, 102] == 0.0   # spread one bin each side


def test_cut_law_knee_and_boost():
    L = np.full((1, 1025), -10.0); S = L - 6.0                        # excess 6 dB, thr 1.5 -> 4.5 dB
    assert np.allclose(bc.cuts(L, S, smooth=1.0, lag=0, attack_ms=0.001), 4.5)
    assert np.allclose(bc.cuts(L, S, smooth=-0.5, lag=0, attack_ms=0.001), -2.25)


def test_apply_gains_identity_and_uniform_cut():
    x = np.random.default_rng(1).standard_normal((12000, 2)) * 0.1
    F = bc.frame_count(len(x))
    y = bc.apply_gains(x, np.zeros((F, 1025)))
    assert np.allclose(y[1984 + 2048:11000], x[2048:11000 - 1984], atol=1e-12)
    y6 = bc.apply_gains(x, np.full((F, 1025), 6.0))
    assert np.allclose(y6[1984 + 2048:11000], x[2048:11000 - 1984] * 10 ** (-0.3), atol=1e-12)


def test_offset_lowers_the_threshold_by_that_many_db():
    x = np.random.default_rng(2).standard_normal((8192, 2)) * 0.1
    a = bc.run(x, offset_db=0.0)
    b = bc.run(x, offset_db=2.0)
    assert np.allclose(a['S'] - b['S'], 2.0)


# ---------------------------------------------------------------- smooth_dsp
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
