"""Tests for the notch logic and both apply paths (Zero Latency bell cascade, Precise STFT)."""
import numpy as np
import pytest
from scipy import signal

from smothe_dsp import (control_run, Params, Cfg, band_centres, band_index, peaking_coeffs, bell_scale, apply_zero, bin_map, bin_gains_db,
                        notch_shape_db, bell_taps, bell_gains, sharpness, pick_notches, track_slots, gain_delay, apply_precise)

CFG = Cfg()
FS = CFG.fs
FC = band_centres(CFG)
rng = np.random.default_rng(3)


def _gain_db(y, x, n=4096):
    return 20 * np.log10(np.sqrt(np.mean(y[-n:] ** 2)) / np.sqrt(np.mean(x[-n:] ** 2)))


# ---------------------------------------------------------------- bins / binmap
def test_bin_map_matches_log_frequency_formula_and_clamps():
    u = bin_map(CFG)
    assert u.shape == (1025,)
    k = 43; f = k * FS / 2048
    assert u[k] == pytest.approx(np.log(f / 20.0) / np.log(1000.0) * 60 - 0.5)
    assert u[0] == 0.0                                         # DC is clamped to the first band
    assert u[1] == pytest.approx(np.log(FS / 2048 / 20.0) / np.log(1000.0) * 60 - 0.5)
    assert u[-1] == 59.0                                       # Nyquist above the last centre
    assert np.all(np.diff(u) >= 0)
    assert bin_map(Cfg(fs=96000.0))[43] == pytest.approx(np.log(2 * f / 20.0) / np.log(1000.0) * 60 - 0.5)


def test_bin_gains_interpolate_linearly_in_band_index():
    u = bin_map(CFG)
    ramp = 0.1 * np.arange(60)
    G = bin_gains_db(ramp[None, :], CFG)
    assert G.shape == (1, 1025)
    assert G[0] == pytest.approx(0.1 * np.clip(u, 0, 59))
    one = np.zeros((1, 60)); one[0, 10] = 6.0
    G = bin_gains_db(one, CFG)[0]
    k = int(np.argmin(np.abs(u - 10.5)))
    assert G[k] == pytest.approx(6.0 * (1 - abs(u[k] - 10.0)))
    assert G.max() <= 6.0 + 1e-12 and G[np.abs(u - 10) >= 1].max() == 0.0


# ---------------------------------------------------------------- notch logic
def test_notch_shape_is_hann_in_hz_with_minimum_width_in_bins():
    df = FS / 2048
    f = np.array([1500.0 - 1, 1500.0, 1500.0 + 1])
    Wf = max(1500.0 * (2 ** CFG.notch_half_oct - 1), CFG.notch_min_bins * df)
    s = notch_shape_db(np.array([1500.0, 1500.0 + Wf / 2, 1500.0 + Wf, 1500.0 + 2 * Wf, 1500.0 - Wf / 2]), 1500.0, 10.0, CFG)
    mul = 1 + 0.5 * (1.5 * df / Wf) ** 2                       # makes up the STFT window loss of narrow notches
    assert 1.2 < mul < 1.25
    assert s == pytest.approx([10.0 * mul, 5.0 * mul, 0.0, 0.0, 5.0 * mul], abs=1e-9)
    # at 100 Hz the bin minimum dominates: half width 1.5 bins, depth x 1.5
    s = notch_shape_db(np.array([100.0 + 1.5 * df, 100.0 + 0.75 * df]), 100.0, 10.0, CFG)
    assert s == pytest.approx([0.0, 7.5], abs=1e-9)


def test_sharpness_separates_tone_from_broad_bump():
    L = np.full((1, 60), -40.0)
    tone = L.copy(); tone[0, 30] += 12.0
    bump = L.copy(); bump[0, 28:33] += 12.0
    mid = L.copy(); mid[0, 30] += 3.5
    assert sharpness(tone)[0, 30] == 1.0
    assert sharpness(tone)[0, 29] == 0.0
    assert sharpness(bump)[0, 30] == 0.0
    assert sharpness(mid)[0, 30] == pytest.approx(0.5)           # P = 3.5 dB: t = (3.5 - 1) / 5 = 0.5 -> smoothstep 0.5
    weak = L.copy(); weak[0, 30] += 1.0
    assert sharpness(weak)[0, 30] == 0.0                         # at the lower edge of the ramp
    assert np.all(sharpness(tone)[0, [0, 1, 58, 59]] == 0.0)


@pytest.mark.parametrize("smooth", [-1.0, 0.0, 0.5, 1.0])
def test_notch_depth_drive_and_offset_of_the_control_chain(smooth):
    """A lone 12 dB tone (sharpness 1): depth = Smooth^0.7 * knee(12 + width gain + 2); Smooth <= 0 gives no notch."""
    L = np.full((300, 60), -40.0)
    L[:, 30] += 12.0
    prm = Params(smooth=smooth, focus=0.0, nodes=[], notches=True, attack_ms=0.5, release_ms=10.0, max_cut=24.0)
    depth = control_run(L, np.full_like(L, -120.0), CFG, prm)['notches'][1]
    band_hz = FC[30] * (2 ** (CFG.oct_per_band / 2) - 2 ** (-CFG.oct_per_band / 2))
    wf = max(FC[30] * (2 ** (1 / 20) - 1), 1.5 * FS / 2048)
    want = max(smooth, 0.0) ** 0.7 * (12.0 + 10 * np.log10(max(band_hz / wf, 1.0)) + 2.0 - 1.5)
    assert np.all(np.isfinite(depth))
    assert depth[-1, 0] == pytest.approx(want, abs=1e-6) and np.all(depth[-1, 1:] == 0.0)


def test_pick_notches_refines_with_parabola_and_keeps_strongest_separated_peaks():
    i = np.arange(60)
    L = (-(i - 30.3) ** 2)[None, :].astype(float)
    rn = np.zeros((1, 60)); rn[0, 30] = 5.0
    idx, depth = pick_notches(rn, L, CFG, count=2)
    assert depth[0, 0] == pytest.approx(5.0) and idx[0, 0] == pytest.approx(30.3, abs=1e-9)
    assert depth[0, 1] == 0.0
    rn = np.zeros((1, 60)); rn[0, 20] = 3.0; rn[0, 40] = 8.0
    idx, depth = pick_notches(rn, np.zeros((1, 60)), CFG, count=1)
    assert depth[0, 0] == 8.0 and idx[0, 0] == pytest.approx(40.0)
    rn = np.zeros((1, 60)); rn[0, 30] = 5.0; rn[0, 31] = 4.0                  # adjacent: only the larger survives
    idx, depth = pick_notches(rn, np.zeros((1, 60)), CFG, count=3)
    assert sorted(depth[0].tolist()) == [0.0, 0.0, 5.0]


def test_track_slots_keeps_a_notch_in_its_slot_when_rank_changes():
    idx = np.array([[30.0, 40.0], [40.0, 30.2], [40.1, 30.2]])               # rank swaps in tick 1
    depth = np.array([[8.0, 3.0], [8.0, 3.0], [8.0, 3.0]])
    i2, d2 = track_slots(idx, depth)
    assert i2[0].tolist() == [30.0, 40.0]
    assert i2[1].tolist() == [30.2, 40.0] and d2[1].tolist() == [3.0, 8.0]
    assert i2[2].tolist() == pytest.approx([30.2, 40.1])


# ---------------------------------------------------------------- Zero Latency
def bell_kernel_sum():
    f0 = FC[30]
    return sum(-_cascade_db([-1.0 if k == i else 0.0 for k in range(60)], [f0])[0] for i in range(60))


def _cascade_db(gains_db, f):
    h = np.ones(len(f), dtype=complex)
    bw = CFG.bell_bw_fac * CFG.oct_per_band
    for fc, g in zip(FC, gains_db):
        if g != 0:
            b, a = peaking_coeffs(fc, g, bw, FS)
            h *= signal.freqz(b, a, worN=f, fs=FS)[1]
    return 20 * np.log10(abs(h))


def test_bell_taps_invert_the_neighbour_overlap_of_the_bells():
    h = bell_taps(CFG)
    assert len(h) % 2 == 1 and np.allclose(h, h[::-1])
    assert bell_scale(CFG) == pytest.approx(1.0 / bell_kernel_sum(), rel=0.05)
    assert h.sum() == pytest.approx(bell_scale(CFG), rel=1e-6)
    j = np.arange(-8, 9)
    f0 = FC[30]
    ratio = 1000 ** (1 / 60)
    kern = np.array([-_cascade_db([-1.0 if k == i else 0.0 for k in range(60)], [f0])[0] for i in 30 + j])   # cut at f0 per dB of bell i
    conv = np.convolve(kern, h, mode='same')
    assert conv[8] == pytest.approx(1.0, abs=0.03)
    assert np.max(np.abs(conv[[5, 6, 7, 9, 10, 11]])) < 0.03


def test_bell_gains_make_an_isolated_cut_land_on_its_band_and_a_uniform_cut_stay_uniform():
    r = np.zeros((1, 60)); r[0, 30] = 6.0
    g = bell_gains(r, CFG)[0]
    assert g.shape == (60,) and g[30] < -6.0 and g[29] > 0           # centre bell cuts deeper, neighbours lift to cancel the overlap
    db = _cascade_db(g, FC[28:33])
    assert db == pytest.approx([0.0, 0.0, -6.0, 0.0, 0.0], abs=0.6)
    u = bell_gains(np.full((1, 60), 5.0), CFG)[0]
    assert u == pytest.approx(np.full(60, -5.0 * bell_scale(CFG)), abs=1e-9)  # edge-replicated: uniform stays uniform


def test_bell_scale_makes_uniform_cascade_flat_at_the_commanded_cut():
    c = bell_scale(CFG)
    assert 0.1 < c < 1.0
    bw = CFG.bell_bw_fac * CFG.oct_per_band
    f = np.geomspace(100, 12000, 400)
    h = np.ones_like(f, dtype=complex)
    for fc in FC:
        b, a = peaking_coeffs(fc, -6.0 * c, bw, FS)
        h *= signal.freqz(b, a, worN=f, fs=FS)[1]
    db = 20 * np.log10(abs(h))
    assert db.mean() == pytest.approx(-6.0, abs=0.25)
    assert db.max() - db.min() < 0.6


def test_apply_zero_is_exact_pass_through_at_zero_reduction():
    x = rng.standard_normal((6000, 2)) * 0.3
    y = apply_zero(x, np.zeros((6000 // CFG.K, 60)), CFG)
    assert np.array_equal(y, x)


def test_apply_zero_single_band_cut_hits_commanded_gain_and_timing():
    n = 48000
    t = np.arange(n)
    x = np.stack([np.sin(2 * np.pi * FC[30] * t / FS)] * 2, 1)
    T = n // CFG.K
    r = np.zeros((T, 60)); r[100:, 30] = 6.0
    y = apply_zero(x, r, CFG)
    assert _gain_db(y[:, 0], x[:, 0]) == pytest.approx(-6.0, abs=0.4)      # deconvolved bell gains realise the commanded cut
    assert np.array_equal(y[:101 * CFG.K], x[:101 * CFG.K])                   # tick 100 acts from sample 101 * K
    assert not np.array_equal(y[101 * CFG.K:101 * CFG.K + 64], x[101 * CFG.K:101 * CFG.K + 64])


def test_apply_zero_channels_are_independent_with_shared_coefficients():
    n = 8000
    x = np.zeros((n, 2)); x[:, 0] = rng.standard_normal(n) * 0.2
    r = np.zeros((n // CFG.K, 60)); r[:, 20:25] = 4.0
    y = apply_zero(x, r, CFG)
    assert np.all(y[:, 1] == 0.0)
    y_mono = apply_zero(np.stack([x[:, 0], x[:, 0]], 1), r, CFG)
    assert np.array_equal(y[:, 0], y_mono[:, 0])


def test_apply_zero_notch_bell_cuts_a_tone_by_its_depth():
    n = 48000
    f = 1500.0
    x = np.stack([np.sin(2 * np.pi * f * np.arange(n) / FS)] * 2, 1)
    T = n // CFG.K
    idx = np.full((T, 1), float(band_index(f, CFG))); depth = np.full((T, 1), 12.0)
    y = apply_zero(x, np.zeros((T, 60)), CFG, notches=(idx, depth))
    assert _gain_db(y[:, 0], x[:, 0]) == pytest.approx(-12.0, abs=0.1)
    f2 = f * 2 ** (1 / 12)                                                    # one semitone away: much less cut
    x2 = np.stack([np.sin(2 * np.pi * f2 * np.arange(n) / FS)] * 2, 1)
    y2 = apply_zero(x2, np.zeros((T, 60)), CFG, notches=(idx, depth))
    assert _gain_db(y2[:, 0], x2[:, 0]) > -4.0


# ---------------------------------------------------------------- Precise
def test_gain_delay_conventions():
    assert gain_delay(CFG, 'centre', 0) == 960
    assert gain_delay(CFG, 'centre', 480) == 480
    assert gain_delay(CFG, 'lead', 480) == 1984 - 480
    assert gain_delay(CFG, 'centre', 5000) == 0                               # look-ahead capped at the frame centre


def test_apply_precise_is_a_pure_delay_of_lat_p_at_zero_reduction():
    n = 20000
    x = rng.standard_normal((n, 2)) * 0.5
    y = apply_precise(x, np.zeros((n // CFG.K, 60)), CFG)
    assert y.shape == x.shape
    assert np.max(np.abs(y[:1984])) < 1e-12
    res = y[1984:] - x[:n - 1984]
    assert 20 * np.log10(np.max(np.abs(res)) + 1e-300) < -250
    y32 = apply_precise(x, np.zeros((n // CFG.K, 60)), CFG, dtype=np.float32)
    assert 20 * np.log10(np.max(np.abs(y32[1984:] - x[:n - 1984]))) < -110


def test_apply_precise_uniform_cut_scales_the_delayed_signal():
    n = 24000
    x = rng.standard_normal((n, 2)) * 0.5
    r = np.full((n // CFG.K, 60), 6.0)
    y = apply_precise(x, r, CFG)
    exp = 10 ** (-6 / 20) * x[:n - 1984]
    assert np.max(np.abs(y[1984 + 4096:] - exp[4096:])) < 1e-9


def test_apply_precise_bin_centred_sine_in_a_flat_band_pair_gets_that_cut():
    n = 30000
    k = 30; f = k * FS / 2048
    x = np.stack([np.sin(2 * np.pi * f * np.arange(n) / FS)] * 2, 1)
    u = float(bin_map(CFG)[k])
    r = np.zeros((n // CFG.K, 60)); r[:, int(np.floor(u)):int(np.floor(u)) + 2] = 8.0     # interpolates to 8 dB around the bin
    y = apply_precise(x, r, CFG)
    assert _gain_db(y[:, 0], np.roll(x[:, 0], 1984)) == pytest.approx(-8.0, abs=0.02)


def test_apply_precise_wide_notch_hits_depth_and_narrow_one_loses_depth_to_window_leakage():
    n = 30000
    k = 64; f = k * FS / 2048
    x = np.stack([np.sin(2 * np.pi * f * np.arange(n) / FS)] * 2, 1)
    T = n // CFG.K
    notch = (np.full((T, 1), float(band_index(f, CFG))), np.full((T, 1), 12.0))
    wide = apply_precise(x, np.zeros((T, 60)), Cfg(notch_half_oct=0.5), notches=notch)
    assert _gain_db(wide[:, 0], np.roll(x[:, 0], 1984)) == pytest.approx(-12.0, abs=0.1)
    plain = apply_precise(x, np.zeros((T, 60)), Cfg(notch_comp=0.0), notches=notch)
    g = _gain_db(plain[:, 0], np.roll(x[:, 0], 1984))
    assert -11.5 < g < -8.0                                                          # Hann leakage into the less-cut neighbour bins
    made_up = apply_precise(x, np.zeros((T, 60)), CFG, notches=notch)
    assert _gain_db(made_up[:, 0], np.roll(x[:, 0], 1984)) == pytest.approx(-12.0, abs=1.0)     # the compensation restores it


def _half_crossing(la_ms, mode):
    n = 40000
    cfg = Cfg(la_ms=la_ms)
    x = np.stack([np.sin(2 * np.pi * 500.0 * np.arange(n) / FS)] * 2, 1)
    m0 = 400
    r = np.zeros((n // cfg.K, 60)); r[m0:, :] = 12.0
    y = apply_precise(x, r, cfg, delay_mode=mode)
    env = np.abs(signal.hilbert(y[:, 0]))
    env_in = np.abs(signal.hilbert(np.roll(x[:, 0], 1984)))
    ratio = env[3000:n - 3000] / env_in[3000:n - 3000]
    cross = int(np.argmax(ratio < 0.5 * (1 + 10 ** (-12 / 20)))) + 3000        # output time
    return cross - 1984, (m0 + 1) * cfg.K                                      # (audio time, time the core first reports the cut)


def test_precise_cut_leads_the_audio_by_the_look_ahead():
    t0, step = _half_crossing(0.0, 'centre')
    t10, _ = _half_crossing(10.0, 'centre')
    assert abs(t0 - step) < 300                                                # centre of the frame sees the cut when it arrives
    assert (t0 - t10) == pytest.approx(480, abs=130)                           # 10 ms look-ahead = 480 samples earlier


def test_lead_convention_lags_by_half_a_window():
    tc, _ = _half_crossing(5.0, 'centre')
    tl, _ = _half_crossing(5.0, 'lead')
    assert tl - tc == pytest.approx(1024, abs=130)
