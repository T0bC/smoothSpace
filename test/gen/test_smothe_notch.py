"""Tracking notches of gen/main.genexpr: sharpness of the 50 ms smoothed band levels, band part x (1 - sharpness), notch depth,
picking of the 6 strongest peaks with parabola refinement, slot identity and the slot pairs in ---gains frames 60..65.
Expected values: smothe_dsp (sharpness, control_run with notches, pick_notches case table of test/smothe_cases.json) and
closed-form hand derivations."""
import json
from pathlib import Path

import numpy as np
import pytest

from smothe_gen import B, K, ROOT, make, set_params, hold_levels
from smothe_dsp import Cfg, Params, band_centres, control_run, knee, sharpness

CFG = Cfg()
CASES = json.loads((ROOT / "test" / "smothe_cases.json").read_text())
FS = CFG.fs
LF_A = 1.0 - np.exp(-K / (FS * 0.05))            # one-pole coefficient of the 50 ms level smoothing, once per tick
BASE = -40.0
HOLD_TOL = 3e-5            # the band bells keep their coefficients within 1e-4 dB (relative response error <= 1.2e-5)


def flat(T):
    """T ticks of a flat -40 dB spectrum."""
    return np.full((T, B), BASE)


def bind(g):
    """Bind specBuf and gainsBuf the way the patch does at load."""
    g.set_buffer("specBuf", [0.0] * (B * 6))
    g.set_buffer("gainsBuf", [[0.0] * (B + 6), [0.0] * (B + 6)])


def slots(g):
    """(idx, depth) of the six slots as the picker holds them this tick (undelayed tables; index 0 for an unused slot like the
    published pairs; the delayed ---gains frames 60..65 are tested in test_smothe_notchshape.py)."""
    si, sd = np.array(g.data("slI")), np.array(g.data("slD"))
    return np.where(sd > 0, si, 0.0), sd


def run_levels(g, L, extra=()):
    """One control tick per row of L (band levels frozen in the envelopes): returns rOut (T, B), slot idx / depth (T, 6) and
    the Data snapshots named in `extra` (T, B)."""
    bind(g)
    hold_levels(g)
    L = np.asarray(L, float)
    r, si, sd, ex = [], [], [], {n: [] for n in extra}
    for t in range(len(L)):
        e = g.data("bkE")
        for i in range(B):
            e[i] = 10.0 ** (L[t, i] / 10.0)
        g.run([], n=K - 1 if t == 0 else K)
        r.append(list(g.data("rOut")))
        a, b = slots(g)
        si.append(a)
        sd.append(b)
        for n in extra:
            ex[n].append(list(g.data(n)))
    return np.array(r), np.array(si), np.array(sd), {n: np.array(v) for n, v in ex.items()}


def tones(T, spec, ramp=0):
    """Flat spectrum with +dB tones: spec = {band: dB}; ramp > 0: every tone fades in linearly over `ramp` ticks."""
    L = flat(T)
    for band, db in spec.items():
        k = np.minimum(np.arange(T) / ramp, 1.0) if ramp else 1.0
        L[:, band] += db * k
    return L


def notch_params(**kw):
    """Smooth 1, reference = plain neighbour mean, fast attack / release so the depths settle within a few ticks."""
    d = dict(smooth=1.0, focus=0.0, nodes=[], notches=True, attack_ms=0.5, release_ms=10.0, max_cut=24.0)
    d.update(kw)
    return Params(**d)


# ---------------------------------------------------------------- sharpness

def test_sharpness_follows_the_smoothstep_of_the_level_over_the_higher_band_two_steps_away():
    """Hand values: P = 6 dB -> 1, 3.5 dB -> 0.5, 1 dB -> 0; bands 0, 1, 58, 59 are always 0; a dip is 0."""
    L = flat(3)
    L[:, 10] += 3.5              # P = 3.5 over both band 8 and 12 -> t = 0.5 -> smoothstep 0.5
    L[:, 20] += 6.0              # P = 6 -> 1
    L[:, 30] += 1.0              # P = 1 -> 0
    L[:, 40] += 2.5              # t = 0.3 -> 0.3 * 0.3 * (3 - 0.6) = 0.216
    L[:, 50] -= 9.0              # a dip
    L[:, 1] += 20.0              # outer bands: never sharp
    L[:, 58] += 20.0
    L[:, 2] += 20.0              # band 2 is allowed (reaches bands 0 and 4)
    g = make()
    set_params(g, notch_params())
    _, _, _, ex = run_levels(g, L, extra=("nhSh",))
    want = np.zeros(B)
    want[10], want[20], want[30], want[40], want[2] = 0.5, 1.0, 0.0, 0.3 * 0.3 * (3 - 2 * 0.3), 1.0
    assert np.abs(ex["nhSh"][-1] - want).max() < 1e-12
    assert want[40] > 0.2 and want[10] == 0.5


def test_sharpness_uses_the_50ms_smoothed_level_not_the_instant_one():
    """A tone appears at tick 5: the one-pole Lf = L + (1 - a)^n (L0 - L) with a = 1 - exp(-32 / (fs * 0.05)) drives the sharpness."""
    T = 400
    L = flat(T)
    L[5:, 25] += 12.0
    g = make()
    set_params(g, notch_params())
    _, _, _, ex = run_levels(g, L, extra=("nhSh", "lfD"))
    n = np.arange(T) - 4.0                                     # ticks since the step (tick 5 = 1 step of smoothing)
    lf25 = np.where(n >= 1, BASE + 12.0 * (1 - (1 - LF_A) ** np.maximum(n, 0)), BASE)
    assert np.abs(ex["lfD"][:, 25] - lf25).max() < 1e-9
    t = np.clip((lf25 - BASE - 1.0) / 5.0, 0, 1)
    assert np.abs(ex["nhSh"][:, 25] - t * t * (3 - 2 * t)).max() < 1e-9
    assert ex["nhSh"][5, 25] == 0.0 and ex["nhSh"][-1, 25] == 1.0 and 0 < ex["nhSh"][40, 25] < 1


def test_sharpness_matches_the_prototype_on_a_moving_spectrum():
    rng = np.random.default_rng(4)
    T = 60
    L = -40.0 + rng.normal(0, 3.0, (T, B))
    L[20:, 33] += 9.0
    g = make()
    set_params(g, notch_params())
    _, _, _, ex = run_levels(g, L, extra=("nhSh",))
    a = LF_A
    lf = np.empty_like(L)
    lf[0] = L[0]
    for t in range(1, T):
        lf[t] = lf[t - 1] + a * (L[t] - lf[t - 1])
    assert np.abs(ex["nhSh"] - sharpness(lf)).max() < 1e-9
    assert 0.1 < ex["nhSh"][-1].max() <= 1.0


# ---------------------------------------------------------------- band part, depth, picking, slots

def full_depth(band, height_db, max_cut=24.0, smooth=1.0):
    """Steady notch depth of a lone tone `height_db` above a flat spectrum:
    Smooth^0.7 * k(e + 10 log10(max(band_Hz / Wf, 1)) + 2 dB) clamped to Max Cut."""
    fc = float(band_centres(CFG)[band])
    band_hz = fc * (2 ** (CFG.oct_per_band / 2) - 2 ** (-CFG.oct_per_band / 2))
    wf = max(fc * (2 ** (1 / 20) - 1), 1.5 * FS / 2048)
    return min(max_cut, smooth ** 0.7 * float(knee(height_db + 10 * np.log10(max(band_hz / wf, 1.0)) + 2.0, 1.5)))


def test_a_lone_tone_gets_the_closed_form_notch_depth_and_no_band_cut():
    g = make()
    set_params(g, notch_params())
    r, si, sd, _ = run_levels(g, tones(300, {30: 12.0}))
    assert abs(sd[-1, 0] - full_depth(30, 12.0)) < 1e-6
    assert sd[-1, 0] > 5.0 and np.all(sd[-1, 1:] == 0.0)
    assert abs(si[-1, 0] - 30.0) < 1e-9                       # flat neighbours: no parabola offset
    assert np.abs(r[-1]).max() < 1e-6                         # band part r_smooth * (1 - 1) = 0 everywhere


def test_a_broad_bump_stays_in_the_bands_and_fills_no_slot():
    bump = flat(300)
    bump[:, 27:34] += 12.0
    g = make()
    set_params(g, notch_params())
    r, _, sd, _ = run_levels(g, bump)
    assert sd.max() == 0.0
    assert r[-1].max() > 3.0


def test_the_band_part_is_scaled_by_one_minus_sharpness():
    """A tone of 3.5 dB (sharpness 0.5): its band cut is half the notch-free band cut, the other half goes to a slot."""
    L = tones(300, {30: 3.5})
    off = make()
    set_params(off, Params(smooth=1.0, focus=0.0, nodes=[], notches=False, attack_ms=0.5, release_ms=10.0, max_cut=24.0))
    r_off = run_levels(off, L)[0]
    on = make()
    set_params(on, notch_params())
    r_on, _, sd, _ = run_levels(on, L)
    assert r_off[-1, 30] > 1.0
    assert abs(r_on[-1, 30] - 0.5 * r_off[-1, 30]) < 1e-6
    assert abs(sd[-1, 0] - 0.5 * full_depth(30, 3.5)) < 1e-6 and sd[-1, 0] > 0.5


@pytest.mark.parametrize("smooth", [-1.0, -0.5, -0.001])
def test_a_negative_smooth_gives_no_notch_and_the_same_band_boost(smooth):
    """A sharp tone (sharpness 1) and a broad bump (sharpness 0): no notch reduction at all, the sharp band is left alone and every
    other band gets exactly the boost of the notch-free control."""
    L = tones(200, {10: 12.0})
    L[:, 27:34] += 8.0
    off = make()
    set_params(off, notch_params(smooth=smooth, notches=False))
    r_off = run_levels(off, L)[0]
    g = make()
    set_params(g, notch_params(smooth=smooth))
    r, _, sd, ex = run_levels(g, L, extra=("rnSt", "nhSh"))
    assert np.all(np.isfinite(r)) and np.all(np.isfinite(ex["rnSt"]))
    assert sd.max() == 0.0 and ex["rnSt"].max() == 0.0
    assert ex["nhSh"][-1, 10] == 1.0 and np.abs(ex["nhSh"][-1][np.arange(B) != 10]).max() == 0.0
    want = r_off.copy()
    want[:, 10] = r[:, 10]
    assert np.abs(r - want).max() < 1e-9
    assert abs(r[-1, 10]) < 1e-9
    assert r[-1].min() < 0.0                                   # there is a boost to compare


@pytest.mark.parametrize("smooth", [0.25, 0.5, 0.8])
def test_the_notch_drive_is_smooth_to_the_power_0p7_and_the_band_part_stays_linear(smooth):
    g = make()
    set_params(g, notch_params(smooth=smooth))
    _, _, sd, _ = run_levels(g, tones(300, {30: 12.0}))
    assert abs(sd[-1, 0] - full_depth(30, 12.0, smooth=smooth)) < 1e-6 and sd[-1, 0] > 1.0
    half = make()                                              # sharpness 0.5: the band keeps half of Smooth * knee(e)
    set_params(half, notch_params(smooth=smooth))
    r = run_levels(half, tones(300, {30: 3.5}))[0]
    assert abs(r[-1, 30] - 0.5 * smooth * float(knee(3.5, 1.5))) < 1e-3


def moving_pattern():
    """Tones that appear at different ticks, grow, fade, one that swaps rank with another, a drifting skirt and a broad bump."""
    T = 140
    rng = np.random.default_rng(7)
    L = -40.0 + rng.normal(0, 0.4, (T, B))
    L[10:, 12] += 14.0
    L[25:, 22] += 10.0
    L[25:90, 41] += 9.0
    L[40:, 50] += np.linspace(0, 12, T - 40)
    L[60:, 30] += 11.0
    L[60:, 31] += 3.0 * np.linspace(0, 1, T - 60)           # skirt on one side: the parabola moves with it
    L[80:, 5:9] += 8.0                                      # broad bump
    L[100:, 22] -= 10.0                                     # tone 22 falls below tone 41 / 12 (rank change)
    return L


@pytest.mark.parametrize("name,prm", [
    ("default", notch_params()),
    ("mix", notch_params(mix=0.7, max_cut=10.0, attack_ms=2.0, release_ms=40.0)),
    ("range", notch_params(range_lo=100.0, range_hi=4000.0)),
    ("weak smooth", notch_params(smooth=0.4)),
])
def test_bands_and_slots_equal_the_prototype_control(name, prm):
    L = moving_pattern()
    g = make()
    set_params(g, prm)
    r, si, sd, _ = run_levels(g, L)
    ref = control_run(L, np.full_like(L, -120.0), CFG, prm)
    ridx, rdep = ref["notches"]
    assert np.abs(r - ref["r"]).max() < 1e-6
    assert np.abs(sd - rdep).max() < 1e-6
    used = rdep > 0
    assert np.abs(np.where(used, si - ridx, 0.0)).max() < 1e-6
    assert used.sum() > 100 and np.abs(rdep).max() > 3.0      # real notches were engaged


def test_range_limits_the_notches():
    prm = notch_params(range_lo=100.0, range_hi=4000.0)
    fc = band_centres(CFG)
    g = make()
    set_params(g, prm)
    _, si, sd, _ = run_levels(g, tones(150, {10: 12.0, 30: 12.0, 55: 12.0}))
    inside = (fc >= 100.0) & (fc <= 4000.0)
    assert inside[30] and not inside[10] and not inside[55]
    assert np.array_equal(np.nonzero(sd[-1] > 0)[0], [0])
    assert abs(si[-1, 0] - 30.0) < 1e-9


def test_only_the_six_strongest_peaks_get_slots_and_the_parabola_refines_the_index():
    heights = {6: 10.0, 14: 13.5, 22: 9.5, 30: 13.0, 38: 9.5, 46: 12.5, 54: 14.0, 26: 11.0}
    L = tones(200, heights)
    L[:, 31] = BASE + 6.0                                      # skirt right of band 30: a = -40, b = -27, c = -34
    g = make()
    set_params(g, notch_params())
    _, si, sd, _ = run_levels(g, L)
    depth = {b: full_depth(b, h) for b, h in heights.items()}   # closed-form steady depth of each lone tone
    order = sorted(depth, key=depth.get)
    assert depth[order[2]] - depth[order[1]] > 0.5              # the cut between 6th and 7th strongest is clear
    got = {int(round(i)): d for i, d in zip(si[-1], sd[-1]) if d > 0}
    assert sorted(got) == sorted(order[2:])
    assert np.all(sd[-1] > 0)
    a, b, c = BASE, BASE + 13.0, BASE + 6.0
    assert abs(si[-1][list(np.round(si[-1])).index(30)] - (30 + 0.5 * (a - c) / (a - 2 * b + c))) < 1e-9
    # first assignment is by depth: the strongest tone sits in slot 0, the next in slot 1
    assert round(si[-1, 0]) == order[-1] and round(si[-1, 1]) == order[-2]


def test_a_slot_keeps_its_tone_when_the_ranks_swap():
    T = 260
    L = flat(T)
    L[:, 40] += 12.0                                           # both tones above 2 kHz: same notch width gain
    L[:, 52] += 9.0
    L[120:, 40] -= 6.0                                         # the first tone becomes the weaker one
    L[120:, 52] += 5.0
    g = make()
    set_params(g, notch_params())
    _, si, sd, _ = run_levels(g, L)
    assert sd[100, 0] > sd[100, 1] > 0 and abs(si[100, 0] - 40) < 0.5 and abs(si[100, 1] - 52) < 0.5
    assert sd[-1, 0] < sd[-1, 1]                              # ranks swapped ...
    assert abs(si[-1, 0] - 40) < 0.5 and abs(si[-1, 1] - 52) < 0.5   # ... slots did not


def test_a_peak_that_moves_one_band_keeps_its_slot_a_jump_of_three_bands_takes_a_new_slot():
    L = flat(450)
    L[:, 20] += 12.0
    L[100:, 20] -= 12.0
    L[100:, 21] += 12.0                                        # moved by one band (<= 1.5)
    L[200:, 21] -= 12.0
    L[200:, 24] += 12.0                                        # moved by three bands
    g = make()
    set_params(g, notch_params())
    _, si, sd, _ = run_levels(g, L)
    live = lambda t: {s: si[t, s] for s in range(6) if sd[t, s] > 1e-3}
    assert list(live(90)) == [0] and abs(live(90)[0] - 20) < 1e-6
    assert list(live(190)) == [0] and abs(live(190)[0] - 21) < 0.5       # same slot
    end = live(449)
    assert list(end) == [1] and abs(end[1] - 24) < 0.5                   # slot 0 faded out, the tone sits in the first free slot
    assert sd[449, 0] < 1e-3 and sd[449, 1] > 5.0


def test_slots_reproduce_the_case_table_pick():
    """Case 'notch' of test/smothe_cases.json: reduction table rn and levels L -> fractional index and depth of the picks. The
    gen~ tables are loaded right before the tick: Smooth 0 makes the reductions release by exactly one one-pole step."""
    c = CASES["notch"]
    g = make()
    set_params(g, Params(smooth=0.0, release_ms=5000.0, notches=True, nodes=[]))
    bind(g)
    hold_levels(g)
    lc = np.array(c["L"])
    lv = np.clip(lc, -120.0, 0.0)                               # the band level floor is -120 dB
    e = g.data("bkE")
    lf = g.data("lfD")
    rn = g.data("rnSt")
    g.H["lfInit"] = 1.0
    for i in range(B):
        e[i] = 10.0 ** (lv[i] / 10.0)
        lf[i] = (lc[i] - LF_A * lv[i]) / (1 - LF_A)             # one smoothing step later Lf is exactly the case level
        rn[i] = c["rn"][i]
    g.run([], n=K - 1)
    ca = 1 - np.exp(-K / (FS * 5.0))                            # release step of 5000 ms
    si, sd = slots(g)
    n = c["count"]
    assert np.abs(sd[:n] - np.array(c["depth"]) * (1 - ca)).max() < 1e-9
    assert np.abs(si[:n][np.array(c["depth"]) > 0] - np.array(c["idx"])[np.array(c["depth"]) > 0]).max() < 1e-9
    assert np.all(sd[n:] == 0.0) and (sd[:n] > 0).sum() == 3


def test_unused_slots_are_published_as_zero_pairs_and_smooth_zero_fills_none():
    g = make()
    set_params(g, notch_params())
    _, si, sd, _ = run_levels(g, tones(120, {30: 12.0}))
    gi, gd = np.array(g.data("gainsBuf", 0)), np.array(g.data("gainsBuf", 1))
    assert len(gi) == B + 6 and len(gd) == B + 6
    assert gd[B] > 5.0 and abs(gi[B] - 30.0) < 1e-9
    assert np.all(gi[B + 1:] == 0.0) and np.all(gd[B + 1:] == 0.0)
    g0 = make()
    set_params(g0, notch_params(smooth=0.0))
    _, si0, sd0, _ = run_levels(g0, tones(120, {30: 12.0, 12: 12.0}))
    assert not si0.any() and not sd0.any()


def drive_rn(g, rows, rel_ms=5000.0):
    """Put a notch-reduction row {band: depth} into rnSt right before every tick (flat levels, Lf flat: peaks sit exactly on their
    band). Smooth 0 makes the reductions release by one one-pole step: depth * (1 - ca), ca = 1 - exp(-32 / (fs * rel))."""
    ca = 1 - np.exp(-K / (FS * rel_ms * 1e-3))
    bind(g)
    hold_levels(g)
    g.H["lfInit"] = 1.0
    out = []
    for t, row in enumerate(rows):
        for i in range(B):
            g.data("bkE")[i] = 10.0 ** (BASE / 10.0)
            g.data("lfD")[i] = BASE
            g.data("rnSt")[i] = row.get(i, 0.0)
        g.run([], n=K - 1 if t == 0 else K)
        si, sd = slots(g)
        out.append((si, sd))
    return out, 1 - ca


def test_slot_identity_follows_the_nearest_peak_within_one_and_a_half_bands():
    """Hand scenario (peaks given directly as reductions): tick 0 fills slots by depth: slot 0 = band 20 (10 dB), slot 1 = band
    40 (8 dB). Tick 1: both move one band and the ranks swap (41 is deeper): the slots stay with their tone. Tick 2: both move
    two bands (> 1.5): nothing matches, the peaks take the free slots by depth (deeper first, from slot 0). Tick 3: the
    peaks vanish: all slots go to depth 0."""
    g = make()
    set_params(g, Params(smooth=0.0, release_ms=5000.0, notches=True, nodes=[]))
    rows = [{20: 10.0, 40: 8.0}, {21: 7.0, 41: 9.0}, {23: 7.0, 43: 9.0}, {}]
    out, f = drive_rn(g, rows)
    (i0, d0), (i1, d1), (i2, d2), (i3, d3) = out
    assert (i0[:2] == [20.0, 40.0]).all() and np.allclose(d0[:2], [10 * f, 8 * f]) and not d0[2:].any()
    assert (i1[:2] == [21.0, 41.0]).all() and np.allclose(d1[:2], [7 * f, 9 * f]) and not d1[2:].any()
    assert (i2[:2] == [43.0, 23.0]).all() and np.allclose(d2[:2], [9 * f, 7 * f]) and not d2[2:].any()
    assert not d3.any() and not i3.any()


def test_a_weaker_peak_does_not_displace_the_six_picked_and_ties_keep_the_lower_band():
    """Seven peaks: the weakest is dropped; two equal depths keep the lower band first (stable ranking)."""
    g = make()
    set_params(g, Params(smooth=0.0, release_ms=5000.0, notches=True, nodes=[]))
    row = {8: 5.0, 14: 6.0, 20: 7.0, 26: 7.0, 32: 4.0, 38: 3.0, 44: 9.0}
    out, f = drive_rn(g, [row])
    si, sd = out[0]
    assert list(si) == [44.0, 20.0, 26.0, 14.0, 8.0, 32.0]
    assert np.allclose(sd, np.array([9, 7, 7, 6, 5, 4]) * f)


def test_a_peak_must_beat_the_two_bands_left_and_reach_the_two_bands_right():
    """Plateau of two equal bands: only the lower band qualifies (strict on the left, >= on the right); a peak with a higher band
    two steps away is no maximum."""
    g = make()
    set_params(g, Params(smooth=0.0, release_ms=5000.0, notches=True, nodes=[]))
    out, f = drive_rn(g, [{20: 6.0, 21: 6.0, 30: 5.0, 32: 5.5, 45: 3.0}])
    si, sd = out[0]
    assert list(si[:3]) == [20.0, 32.0, 45.0]                    # by depth: 6, 5.5, 3; bands 21 and 30 are no maxima
    assert np.allclose(sd, np.array([6.0, 5.5, 3.0, 0, 0, 0]) * f)
