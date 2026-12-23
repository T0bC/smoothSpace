"""Tests for smothe_notch_study.py: the parametrised tracking-notch prototype used to compare retune candidates.
Expectations are hand-derived (Hann window spectrum, shape formulae) or the existing reference implementation."""
import numpy as np

from smothe_dsp import Cfg, Params, control_run, apply_precise, analyse, sharpness
from smothe_notch_study import (NotchCfg, OLD, before, sharpness_p, shape_db, effective_cut_db, control_variant, apply_variant,
                                tone_cut_db)

FS = 48000.0
DF = FS / 2048


def _scene(seconds=1.0):
    n = int(seconds * FS)
    t = np.arange(n) / FS
    x = 0.02 * np.random.default_rng(1).standard_normal(n) + 0.3 * np.sin(2 * np.pi * 1000 * t)
    return np.stack([x, x], 1)


def test_sharpness_threshold_and_slope():
    L = np.zeros((1, 9))
    L[0, 4] = 4.0                                     # prominence 4 dB over the bands two away
    assert sharpness_p(L, 1.0, 6.0)[0, 4] == 0.5      # (4 - 1) / 6 = 0.5, smoothstep(0.5) = 0.5
    assert np.array_equal(sharpness_p(L, 1.0, 5.0), sharpness(L))


def test_shape_flat_top():
    f = np.array([1000.0, 1040.0, 1070.0, 1100.0])
    v = shape_db(f, 1000.0, 8.0, 100.0, 0.4)          # flat to 40 Hz, raised cosine 40..100 Hz
    assert np.allclose(v, [8.0, 8.0, 4.0, 0.0])


def test_effective_cut_on_bin_hand_value():
    # Hann |W|^2 at an on-bin tone: 1 at the bin, 0.25 one bin away, 0 further; half width 1.5 bins -> shape 0.25 at 1 bin
    g0, g1 = 10 ** (-12 / 20), 10 ** (-3 / 20)
    want = -20 * np.log10((g0 + 0.5 * g1) / 1.5)
    got = effective_cut_db(12.0, 20 * DF, Cfg(), before())
    assert abs(got - want) < 1e-6


def test_effective_cut_matches_real_apply():
    cfg, nc = Cfg(), NotchCfg()
    f0 = 43.3 * DF
    x = np.sin(2 * np.pi * f0 * np.arange(int(FS)) / FS)
    x2 = np.stack([x, x], 1)
    T = len(x) // cfg.K
    idx = np.full((T, 6), 0.0)
    dep = np.zeros((T, 6))
    idx[:, 0] = cfg.B * np.log(f0 / 20) / np.log(1000) - 0.5
    dep[:, 0] = 12.0
    y = apply_variant(x2, np.zeros((T, cfg.B)), (idx, dep), cfg, nc)
    got = tone_cut_db(x2[24000:40000], y[24000 + cfg.lat_p:40000 + cfg.lat_p])
    assert abs(got - effective_cut_db(12.0, f0, cfg, nc)) < 0.05


def test_flat_top_wide_notch_reaches_nominal_depth():
    nc = before(min_bins=3.0, flat=0.5)             # flat within 1.5 bins of the centre
    assert abs(effective_cut_db(12.0, 40 * DF, Cfg(), nc) - 12.0) < 0.01
    assert effective_cut_db(12.0, 40.5 * DF, Cfg(), nc) > 11.0


def test_tone_cut_db_of_a_scaled_signal():
    x = np.sin(np.arange(1000) * 0.3)
    assert abs(tone_cut_db(x, 0.5 * x) - 6.0206) < 1e-3


def test_default_variant_equals_reference_chain():
    cfg, prm = Cfg(), Params(notches=True)
    x = _scene()
    L = analyse(x, cfg)
    a = control_variant(L, cfg, prm, NotchCfg())
    b = control_run(L, np.full_like(L, -120.0), cfg, prm)
    assert np.array_equal(a['r'], b['r'])
    assert np.array_equal(a['notches'][0], b['notches'][0]) and np.array_equal(a['notches'][1], b['notches'][1])
    assert b['notches'][1].max() > 1.0
    ya = apply_variant(x, a['r'], a['notches'], cfg, NotchCfg())
    yb = apply_precise(x, b['r'], cfg, notches=b['notches'])
    assert np.max(np.abs(ya - yb)) < 1e-12


def test_drive_exponent_and_offset_deepen_notches():
    cfg, prm = Cfg(), Params(notches=True, max_cut=24.0, nodes=[])
    L = analyse(_scene(), cfg)
    base = control_variant(L, cfg, prm, before())['rn_open']
    more = control_variant(L, cfg, prm, before(drive_exp=0.5))['rn_open']
    on = base > 0.5
    assert on.any()
    assert np.allclose(more[on], base[on] * np.sqrt(2.0))       # Smooth 0.5: 0.5 ** 0.5 / 0.5 = sqrt 2


def test_sharpness_mean_of_flanks():
    L = np.zeros((1, 9))
    L[0, 4], L[0, 6] = 8.0, 6.0                       # flanks two away: 0 and 6 dB -> mean 3, max 6
    assert sharpness_p(L, 2.5, 5.0, 'mean')[0, 4] == 0.5      # (8 - 3 - 2.5) / 5
    assert sharpness_p(L, 2.5, 5.0, 'max')[0, 4] == 0.0       # 8 - 6 = 2 < 2.5


def test_depth_multiplier_compensates_the_window_loss():
    cfg = Cfg()
    g0, g1 = 10 ** (-18 / 20), 10 ** (-4.5 / 20)      # nominal 12 dB * 1.5 = 18 dB, 0.25 of it one bin away
    want = -20 * np.log10((g0 + 0.5 * g1) / 1.5)
    assert abs(effective_cut_db(12.0, 20 * DF, cfg, before(depth_mul=1.5)) - want) < 1e-6
    x = np.stack([np.sin(2 * np.pi * 20 * DF * np.arange(int(FS)) / FS)] * 2, 1)
    T = len(x) // cfg.K
    idx, dep = np.zeros((T, 6)), np.zeros((T, 6))
    idx[:, 0] = cfg.B * np.log(20 * DF / 20) / np.log(1000) - 0.5
    dep[:, 0] = 12.0
    y = apply_variant(x, np.zeros((T, cfg.B)), (idx, dep), cfg, before(depth_mul=1.5))
    assert abs(tone_cut_db(x[24000:40000], y[24000 + cfg.lat_p:40000 + cfg.lat_p]) - want) < 0.05


def test_prominence_excess_floor():
    cfg, prm = Cfg(), Params(notches=True, max_cut=24.0, nodes=[], smooth=1.0)
    L = np.full((200, cfg.B), -40.0)
    L[:, 30] = -30.0                                  # 10 dB over both flanks
    base = control_variant(L, cfg, prm, before(width_gain=False))['rn_open']
    got = control_variant(L, cfg, prm, before(width_gain=False, prom_excess=3.0))['rn_open']
    # excess = 10 + 3 = 13 dB, sharpness 1, knee 13 - 1.5
    assert abs(got[-1, 30] - 11.5) < 1e-9
    assert got[-1, 30] > base[-1, 30] and got[-1, 29] == base[-1, 29]


def test_faded_compensation_acts_on_narrow_notches_only():
    cfg = Cfg()
    nc, flat_mul = before(depth_mul=1.5, mul_fade=True), before(depth_mul=1.5)
    # half width at the 1.5-bin floor: full multiplier
    assert abs(effective_cut_db(12.0, 20 * DF, cfg, nc) - effective_cut_db(12.0, 20 * DF, cfg, flat_mul)) < 1e-9
    # 12 kHz: half width = 12000 * (2 ** (1 / 20) - 1) Hz = 18 bins, multiplier 1 + 0.5 * (1.5 / 18) ** 2
    f = 512 * DF
    bins = f * (2 ** 0.05 - 1) / DF
    plain = effective_cut_db(12.0 * (1 + 0.5 * (1.5 / bins) ** 2), f, cfg, before())
    assert abs(effective_cut_db(12.0, f, cfg, nc) - plain) < 1e-9
    assert plain < 12.1


def test_the_old_baseline_is_reproducible_with_explicit_constants():
    """before(): linear drive, threshold 2.5 dB, no offset, plain depth. A lone 12 dB tone gets Smooth * knee(12 + width gain)."""
    assert OLD == dict(sharp_lo=2.5, drive_exp=1.0, offset_db=0.0, depth_mul=1.0, mul_fade=False)
    cfg, prm = Cfg(), Params(notches=True, max_cut=24.0, nodes=[], focus=0.0, smooth=0.5)
    L = np.full((200, cfg.B), -40.0)
    L[:, 30] = -28.0
    fc = 20.0 * 1000.0 ** (30.5 / 60)
    gain = 10 * np.log10(fc * (2 ** (cfg.oct_per_band / 2) - 2 ** (-cfg.oct_per_band / 2)) / max(fc * (2 ** 0.05 - 1), 1.5 * DF))
    old = control_variant(L, cfg, prm, before())['rn_open'][-1, 30]
    new = control_variant(L, cfg, prm, NotchCfg())['rn_open'][-1, 30]
    assert abs(old - 0.5 * (12.0 + gain - 1.5)) < 1e-9
    assert abs(new - 0.5 ** 0.7 * (12.0 + gain + 2.0 - 1.5)) < 1e-9
    P = np.zeros((1, 9))
    P[0, 4] = 5.0
    assert sharpness_p(P, before().sharp_lo, before().sharp_span)[0, 4] == 0.5
