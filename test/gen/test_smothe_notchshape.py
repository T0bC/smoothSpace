"""Notch shapes and Delta flag of gen/main.genexpr: the six notch slots of ---gains (frames 60..65) get the same delay as the band
reductions, and the per-bin notch depth buffer ---notchdb (1024 frames, dB, positive = cut) holds the sum of the Hann shapes of the
delayed slots, rewritten sparsely (only the bins inside the notches, only when a slot changed). The pfft~ patch adds that buffer to
the band reduction of each bin.
Expected values: smothe_dsp.notch_shape_db (the prototype's Hann in Hz, half width Wf) summed over the slots at the bin
frequencies k * fs / 2048, band_freq for the slot frequency; the control run's own undelayed slots shifted by the expected ticks."""
import numpy as np
import pytest

from smothe_gen import B, K, make, set_params
from smothe_dsp import Cfg, Params, band_freq, notch_shape_db
from test_smothe_gaindelay import ticks_expected
from test_smothe_notch import moving_pattern, notch_params

BINS = 1024


def bind(g):
    """Bind every buffer the way the patch does at load (specBuf, gainsBuf, binmapBuf, notchBuf, metaBuf)."""
    g.set_buffer("specBuf", [0.0] * (B * 6))
    g.set_buffer("gainsBuf", [[0.0] * (B + 6), [0.0] * (B + 6)])
    g.set_buffer("binmapBuf", [[0.0] * BINS, [0.0] * BINS])
    g.set_buffer("notchBuf", [0.0] * BINS)
    g.set_buffer("metaBuf", [0.0] * 16)


def expected_db(slots, sr=48000):
    """Sum over (fractional band index, depth dB) slots of the prototype's notch shape at the bin frequencies."""
    cfg = Cfg(fs=sr)
    f = np.arange(BINS) * sr / 2048
    out = np.zeros(BINS)
    for idx, depth in slots:
        if depth > 0:
            out += notch_shape_db(f, float(band_freq(idx, cfg)), depth, cfg)
    return out


def inject(g, slots):
    """Write slot (index, depth) pairs into the slot tables as the notch picker would leave them (notches stay off in the Params)."""
    si, sd = g.data("slI"), g.data("slD")
    for n in range(6):
        si[n], sd[n] = slots[n] if n < len(slots) else (0.0, 0.0)


def settle(g, slots, att=5.0, sr=48000, extra_ticks=2):
    """Inject `slots`, run until the delayed stream has reached the buffer; returns ---notchdb."""
    inject(g, slots)
    g.run([], n=K * (ticks_expected(att, sr) + extra_ticks))
    return np.array(g.buffer("notchBuf"))


def fresh(sr=48000, att=5.0):
    """Program with notches off in the Params (slot tables stay as injected), all buffers bound."""
    g = make(sr)
    set_params(g, Params(smooth=0.0, attack_ms=att, notches=False))
    bind(g)
    return g


@pytest.mark.parametrize("name,slots", [
    ("one slot at 1 kHz band", [(30.0, 9.0)]),
    ("fractional index in the highs (wide notch)", [(52.4, 14.0)]),
    ("lowest band edge: shape reaches below bin 0", [(0.0, 12.0)]),
    ("highest band edge", [(59.0, 12.0)]),
    ("two overlapping notches add in dB", [(40.0, 8.0), (40.7, 6.0)]),
    ("all six slots, one unused", [(5.2, 10.0), (14.0, 7.5), (23.5, 12.0), (33.3, 5.0), (47.9, 9.0), (57.0, 0.0)]),
])
def test_notch_buffer_is_the_sum_of_the_prototype_hann_shapes(name, slots):
    g = fresh()
    got = settle(g, slots)
    want = expected_db(slots)
    assert want.max() > 4.0                                              # the case really cuts
    assert np.max(np.abs(got - want)) < 1e-9, name


def test_notch_buffer_at_96_khz_uses_the_bin_spacing_of_that_rate():
    slots = [(30.0, 9.0), (50.0, 6.0)]
    g = fresh(sr=96000)
    got = settle(g, slots, sr=96000)
    assert np.max(np.abs(got - expected_db(slots, sr=96000))) < 1e-9
    assert np.max(np.abs(got - expected_db(slots, sr=48000))) > 1.0      # not the 48 kHz table


def test_nothing_is_visible_before_the_delay_and_the_first_notch_appears_exactly_at_the_band_delay():
    d = ticks_expected(5.0, 48000)
    g = fresh()
    inject(g, [(30.0, 9.0)])
    g.run([], n=K * d)                                                   # ticks 1..d: the ring still hands out older (empty) ticks
    assert not any(g.buffer("notchBuf"))
    g.run([], n=K)
    assert np.max(np.abs(np.array(g.buffer("notchBuf")) - expected_db([(30.0, 9.0)]))) < 1e-9


def test_a_moved_notch_leaves_no_trace_in_its_old_bins_and_a_removed_one_clears_fully():
    g = fresh()
    settle(g, [(30.0, 9.0), (45.0, 6.0)])
    got = settle(g, [(36.0, 9.0), (45.0, 6.0)], extra_ticks=3)
    assert np.max(np.abs(got - expected_db([(36.0, 9.0), (45.0, 6.0)]))) < 1e-9
    got = settle(g, [], extra_ticks=3)
    assert not got.any()


def test_depth_change_rewrites_with_the_new_depth_and_same_slots_are_not_rewritten():
    g = fresh()
    settle(g, [(30.0, 9.0)])
    buf = g.buffer("notchBuf")
    k0 = int(np.argmax(buf))
    sentinel = 77.0
    buf[BINS - 5] = sentinel                                            # outside every notch: only a rewrite of the whole buffer would clear it
    buf[k0] = 123.0                                                      # inside the notch: a rewrite would restore the shape value
    run_ticks_more_silent(g, 5)
    assert buf[BINS - 5] == sentinel and buf[k0] == 123.0                # unchanged slot: nothing is touched, not even its own bins
    inject(g, [(30.0, 5.0)])
    run_ticks_more_silent(g, ticks_expected(5.0, 48000) + 1)
    assert buf[BINS - 5] == sentinel                                     # bins outside the notch are never written
    assert abs(buf[k0] - expected_db([(30.0, 5.0)])[k0]) < 1e-9


def run_ticks_more_silent(g, ticks):
    """Run `ticks` control ticks on silence."""
    g.run([], n=K * ticks)


def test_unbound_notch_buffer_does_not_disturb_the_gains():
    g = make()
    set_params(g, Params(smooth=0.0, notches=False))
    g.set_buffer("gainsBuf", [[0.0] * (B + 6), [0.0] * (B + 6)])
    inject(g, [(30.0, 9.0)])
    g.run([], n=K * 30)
    si = g.buffer("gainsBuf", 0)
    assert si[B] == 30.0 and g.buffer("gainsBuf", 1)[B] == 9.0         # slot pair delivered, no error without ---notchdb


def snapshot_run(prm, L, att):
    """Run the control on frozen band levels; per tick the undelayed rOut / slot tables and the published gains frames."""
    g = make()
    set_params(g, prm)
    bind(g)
    g.run([], n=1)
    for i in range(B):
        g.data("bkEA")[i] = 0.0
    snap = {n: [] for n in ("rOut", "slI", "slD")}
    gains, notch = [], []
    for t in range(len(L)):
        e = g.data("bkE")
        for i in range(B):
            e[i] = 10.0 ** (L[t, i] / 10.0)
        g.run([], n=K - 1 if t == 0 else K)
        for n in snap:
            snap[n].append(list(g.data(n)))
        gains.append([list(g.buffer("gainsBuf", 0)), list(g.buffer("gainsBuf", 1))])
        notch.append(list(g.buffer("notchBuf")))
    return {n: np.array(v) for n, v in snap.items()}, np.array(gains), np.array(notch)


def test_slot_frames_have_the_same_delay_as_the_band_frames_and_the_buffer_follows_them():
    att = 2.0
    prm = notch_params(attack_ms=att, release_ms=40.0)
    L = moving_pattern()
    snap, gains, notch = snapshot_run(prm, L, att)
    d = ticks_expected(att, 48000)
    used = snap["slD"] > 0
    assert used.sum() > 100
    for t in range(len(L)):
        want_r = snap["rOut"][t - d] if t >= d else np.zeros(B)
        want_i = np.where(snap["slD"][t - d] > 0, snap["slI"][t - d], 0.0) if t >= d else np.zeros(6)
        want_d = snap["slD"][t - d] if t >= d else np.zeros(6)
        assert np.max(np.abs(gains[t, 0, :B] - want_r)) < 1e-12, f"band tick {t}"
        assert np.max(np.abs(gains[t, 0, B:] - want_i)) < 1e-12, f"slot index tick {t}"
        assert np.max(np.abs(gains[t, 1, B:] - want_d)) < 1e-12, f"slot depth tick {t}"
        slots = list(zip(want_i, want_d))
        assert np.max(np.abs(notch[t] - expected_db(slots))) < 1e-9, f"notch buffer tick {t}"
    # sharp: one tick earlier or later is a different slot stream
    t = 100
    assert not np.array_equal(snap["slD"][t - d], snap["slD"][t - d - 1]) or not np.array_equal(snap["slI"][t - d], snap["slI"][t - d - 1])
    assert not np.array_equal(notch[t], notch[t - 1]) or not np.array_equal(notch[t + 1], notch[t])


@pytest.mark.parametrize("band", [10.0, 50.0])
def test_the_written_depth_makes_up_the_window_loss_of_narrow_notches(band):
    """Closed form: depth * (1 + 0.5 * (1.5 bins / Wf)^2) * Hann; x 1.5 at the width floor, near x 1 for wide notches. The slot
    depth published in ---gains stays the plain one."""
    g = fresh()
    got = settle(g, [(band, 9.0)])
    df = 48000 / 2048
    fn = 20.0 * 1000.0 ** ((band + 0.5) / 60.0)
    wf = max(fn * (2 ** (1 / 20) - 1), 1.5 * df)
    mul = 1.0 + 0.5 * (1.5 * df / wf) ** 2
    k = int(round(fn / df))
    assert abs(got[k] - 9.0 * mul * 0.5 * (1 + np.cos(np.pi * abs(k * df - fn) / wf))) < 1e-9
    assert (mul == 1.5) if band == 10.0 else (1.0 < mul < 1.02)
    assert g.buffer("gainsBuf", 1)[B] == 9.0


# ---------------------------------------------------------------- Delta flag

def test_delta_param_is_published_to_meta_frame_9_and_defaults_to_off():
    g = make()
    set_params(g, Params(smooth=0.0, notches=False))
    bind(g)
    meta = g.buffer("metaBuf")
    g.run([], n=256)
    assert meta[9] == 0.0
    g.set_param("deltaOn", 1)
    g.run([], n=255)
    assert meta[9] == 0.0                                                 # published every 256 samples, not in between
    g.run([], n=1)
    assert meta[9] == 1.0
    g.set_param("deltaOn", 0)
    g.run([], n=256)
    assert meta[9] == 0.0
    assert meta[0] == 0.0 and meta[5] == 0.0 and meta[8] == 0.0           # frame 8 (latency) and the others are not touched
