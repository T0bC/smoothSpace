"""Zero Latency apply stage and output stage of gen/main.genexpr: series RBJ peaking bells at the 60 band centres (gains =
-(13-tap deconvolution of the band reductions), skipped at |gain| < 1e-4 dB), then Delta, output gain and the Precise select.
Expected values: smothe_dsp.bell_gains / peaking_coeffs / apply_zero (float64) fed with the reductions the gen~ control stage
itself produced (so the apply stage is tested alone). The envelopes are frozen at given levels, Mix per tick drives the pattern."""
import numpy as np
import pytest

from smothe_gen import B, K, make, set_params
from smothe_dsp import Cfg, Params, apply_zero, band_centres, bell_bw, bell_gains, peaking_coeffs

CFG = Cfg()
FC = band_centres(CFG)
GAIN_HOLD = 1e-4            # dB: a bell whose gain moved less than this keeps its coefficients (documented hold threshold)


def pattern(T=14):
    """Band levels (T, B): tilt + noise, a resonance on band 30 from tick 1 and one on band 12 from tick 3."""
    rng = np.random.default_rng(11)
    L = -30.0 - 0.15 * np.arange(B) + rng.normal(0, 1.0, (T, B))
    L[1:, 30] += 14.0
    L[3:, 12] += 10.0
    return L


MIX = [1, 1, 1, 1, 0, 0, 1, 1, 0.5, 1, 1, 0, 1, 1]      # per tick; Mix 0 drops every band to exactly 0 dB


def fast_params(**kw):
    """Smooth 1 with a fast attack so the reductions reach the bells in a few ticks."""
    return Params(smooth=1.0, attack_ms=0.5, release_ms=10.0, focus=0.0, **kw)


def run_audio(g, x, L, mix=None, probe=True):
    """Feed stereo input x (n, 2) with the envelopes frozen at L[m] for block m (32 samples, control tick at its last sample).
    Returns out (n, 2), r (T, B) = rOut after each tick and, when probe, (gl, co) = casGl / casCo read right after the first
    sample of block m >= 1 (the coefficients of tick m - 1 are in place there), as arrays (T - 1, B) / (T - 1, B * 4)."""
    n = len(x)
    T = n // K
    out = np.zeros((n, 2))
    r, gl, co = [], [], []
    for m in range(T):
        e = g.data("bkE")
        for i in range(B):
            e[i] = 10.0 ** (L[m, i] / 10.0)
        if mix is not None:
            g.set_param("mixAmt", mix[m])
        s0 = m * K
        first = g.run([x[s0:s0 + 1, 0].tolist(), x[s0:s0 + 1, 1].tolist()], n=1)
        if m == 0:
            for i in range(B):
                g.data("bkEA")[i] = 0.0                     # hold the envelopes from now on
        o = [first]
        if probe and m >= 1:
            gl.append(list(g.data("casGl")))
            co.append(list(g.data("casCo")))
        o.append(g.run([x[s0 + 1:s0 + K, 0].tolist(), x[s0 + 1:s0 + K, 1].tolist()], n=K - 1))
        out[s0:s0 + K, 0] = o[0][0] + o[1][0]
        out[s0:s0 + K, 1] = o[0][1] + o[1][1]
        r.append(list(g.data("rOut")))
    return out, np.array(r), np.array(gl), np.array(co)


def noise(n, seed=5):
    return np.random.default_rng(seed).standard_normal((n, 2)) * 0.3


def test_smooth_zero_is_an_exact_null():
    g = make()
    set_params(g, Params(smooth=0.0))
    x = noise(8 * K)
    out, r, _, _ = run_audio(g, x, pattern(8))
    assert not r.any()
    assert np.array_equal(out, x)


def test_bell_gains_are_the_deconvolution_of_the_reductions():
    g = make()
    set_params(g, fast_params())
    x = noise(len(MIX) * K)
    _, r, gl, _ = run_audio(g, x, pattern(), MIX)
    want = bell_gains(r[:-1], CFG)                                     # (T - 1, B)
    want = np.where(np.abs(want) > 1e-4, want, 0.0)
    got_prev = np.vstack([np.zeros((1, B)), gl[:-1]])
    assert np.abs(gl - want).max() < GAIN_HOLD
    fresh = (got_prev == 0.0) & (want != 0.0)                          # bells that (re)start: no hold, exact value
    assert fresh.sum() > 50
    assert np.abs(gl - want)[fresh].max() < 1e-9
    assert np.abs(want).max() > 10.0                                   # a real cut was engaged (not a trivial all-zero case)


def test_a_lone_cut_gets_the_documented_neighbour_boost():
    """Hand derivation from the plan: a cut r at one band needs -1.7402 r at the band and +0.7871 r on each neighbour."""
    g = make()
    L = np.full((6, B), -40.0)
    L[:, 30] = -10.0                                                    # one overshoot far above a flat reference
    set_params(g, Params(smooth=1.0, attack_ms=0.5, focus=0.0, max_cut=12.0, nodes=[]))
    _, r, gl, _ = run_audio(g, noise(6 * K), L)
    rr = r[-2]
    assert abs(rr[30] - 12.0) < 0.2 and np.abs(np.delete(rr, 30)).max() < 0.05
    assert abs(gl[-1][30] - (-1.740198 * rr[30])) < 0.01
    assert abs(gl[-1][29] - 0.787066 * rr[30]) < 0.01 and abs(gl[-1][31] - 0.787066 * rr[30]) < 0.01


@pytest.mark.parametrize("sr", [44100, 48000, 96000])
def test_bell_coefficients_equal_the_rbj_peaking_filter(sr):
    g = make(sr)
    set_params(g, fast_params())
    _, r, gl, co = run_audio(g, noise(len(MIX) * K), pattern(), MIX)
    act = np.abs(gl) > 1e-4
    assert act.sum() > 40
    b, a = peaking_coeffs(FC[None, :], gl, bell_bw(CFG), float(sr))      # from the gains the program used
    co = co.reshape(-1, B, 4)                                           # b0, a1 (= b1), b2, a2 per band
    for k, ref in enumerate((b[..., 0], a[..., 1], b[..., 2], a[..., 2])):
        assert np.abs(np.where(act, co[..., k] - ref, 0.0)).max() < 1e-12
    assert np.abs(np.where(act, b[..., 1] - a[..., 1], 0.0)).max() < 1e-15   # RBJ peaking: b1 == a1 (the program stores one)


def test_a_bell_has_its_commanded_gain_at_its_centre():
    g = make()
    set_params(g, fast_params())
    _, _, gl, co = run_audio(g, noise(len(MIX) * K), pattern(), MIX)
    t = 3                                                                # a tick with several engaged bells (Mix 1)
    i = int(np.argmax(np.abs(gl[t])))
    b0, a1, b2, a2 = co[t].reshape(B, 4)[i]
    w = 2 * np.pi * FC[i] / CFG.fs
    z = np.exp(-1j * w)
    h = (b0 + a1 * z + b2 * z * z) / (1 + a1 * z + a2 * z * z)
    assert abs(20 * np.log10(abs(h)) - gl[t][i]) < 1e-9


def jitter(L, sigma=4.0):
    """Band levels that move by several dB every tick, so every active bell's gain changes by far more than the hold."""
    return L + np.random.default_rng(2).normal(0, sigma, L.shape)


@pytest.mark.parametrize("name", ["jittering", "settling"])
def test_full_run_equals_apply_zero_with_stateful_pattern(name):
    """Reductions from the gen control (Mix toggled so bells switch off and restart), audio through the gen cascade versus
    apply_zero on the same reductions. Both are float64 transposed direct form II; only the order of two additions differs.
    A bell keeps its coefficients while its gain moves less than 1e-4 dB (hold, also for the weak gains of the tails), a relative
    response error <= 1.2e-5 inside that bell; measured 8.8e-9, and exactly 0 with the hold off. Tolerance 1e-6: a wrong tap or
    coefficient (1e-3 dB) gives >= 3e-5, so it still catches real errors. Jittering levels move the gains every tick,
    settling levels let them converge (many holds)."""
    g = make()
    set_params(g, fast_params())
    x = noise(len(MIX) * K)
    L = jitter(pattern()) if name == "jittering" else pattern()
    out, r, _, _ = run_audio(g, x, L, MIX, probe=False)
    ref = apply_zero(x, r, CFG)
    assert np.abs(out - ref).max() < 1e-6
    assert np.abs(ref - x).max() > 0.05                                # the cascade really changed the signal


def test_coefficients_of_a_tick_act_from_the_next_block():
    """Tick 0 is computed at sample 31 (last of block 0) and acts from sample 32: before that the output is the input."""
    g = make()
    set_params(g, fast_params())
    x = noise(3 * K)
    out, r, _, _ = run_audio(g, x, pattern(3), probe=False)
    assert np.abs(r[0]).max() > 0.1
    assert np.array_equal(out[:K], x[:K])
    assert out[K, 0] != x[K, 0] and out[K, 1] != x[K, 1]


def test_left_and_right_use_the_same_gains():
    g = make()
    set_params(g, fast_params())
    x = noise(6 * K)[:, :1].repeat(2, axis=1)
    out, _, _, _ = run_audio(g, x, pattern(6), probe=False)
    assert np.array_equal(out[:, 0], out[:, 1])
    assert np.abs(out - x).max() > 0.01


def test_a_sub_threshold_gain_change_keeps_the_coefficients():
    """The program recomputes a bell only when its gain moved more than the hold from the gain the coefficients stand for.
    With converged reductions (constant levels) the new gain is known; the stored gain is displaced by less / more than the hold."""
    g = make()
    set_params(g, fast_params())
    L = np.tile(pattern(14)[-1], (20, 1))
    _, _, gl, _ = run_audio(g, noise(20 * K), L)
    i = int(np.argmax(np.abs(gl[-1])))
    gain = gl[-1][i]
    for shift, recomputed in ((0.5 * GAIN_HOLD, False), (2.0 * GAIN_HOLD, True)):
        g.data("casGl")[i] = gain + shift
        for k in range(4):
            g.data("casCo")[4 * i + k] = 7.0                             # sentinel coefficients
        g.data("casRl")[i] += 1.0                                        # the reduction counts as changed
        g.run([[0.0] * (2 * K)] * 2, n=2 * K)
        stored = list(g.data("casCo")[4 * i:4 * i + 4])
        assert (stored != [7.0] * 4) == recomputed
        assert abs(g.data("casGl")[i] - (gain if recomputed else gain + shift)) < 5e-5   # converged reductions: gain known to ~1e-5


def test_bands_outside_the_range_are_skipped():
    g = make()
    prm = fast_params(range_lo=1000.0, range_hi=2000.0)
    set_params(g, prm)
    _, _, gl, _ = run_audio(g, noise(len(MIX) * K), pattern(), MIX)
    inside = np.nonzero((FC >= 1000.0) & (FC <= 2000.0))[0]
    far = np.ones(B, bool)
    far[max(inside.min() - 6, 0):inside.max() + 7] = False              # the 13-tap spread reaches 6 bands beyond the range
    assert np.abs(gl[:, far]).max() == 0.0
    assert g.history("casN") < len(inside) + 13


def test_delta_outputs_input_minus_cascade_output():
    x = noise(len(MIX) * K)
    outs = []
    for delta in (0, 1):
        g = make()
        set_params(g, fast_params())
        g.set_param("deltaOn", delta)
        outs.append(run_audio(g, x, pattern(), MIX, probe=False)[0])
    assert np.abs(outs[1] - (x - outs[0])).max() < 1e-14
    assert np.abs(outs[1]).max() > 0.05


def test_delta_is_silent_when_nothing_is_cut():
    g = make()
    set_params(g, Params(smooth=0.0))
    g.set_param("deltaOn", 1)
    out, _, _, _ = run_audio(g, noise(4 * K), pattern(4), probe=False)
    assert not out.any()


def test_output_gain_scales_the_output_after_the_smoothing_settles():
    x = noise(4000)
    g = make()
    set_params(g, Params(smooth=0.0))
    g.set_param("outGainDb", -6.0)
    out, _, _, _ = run_audio(g, x, np.full((4000 // K, B), -40.0), probe=False)
    n = (4000 // K) * K
    assert np.abs(out[n - 64:n] - x[n - 64:n] * 10.0 ** (-6.0 / 20.0)).max() < 1e-12
    assert abs(out[0, 0]) > 0.7 * abs(x[0, 0])                           # the gain glides in: sample 0 is still near unity


def test_output_gain_has_no_step_when_it_changes():
    g = make()
    set_params(g, Params(smooth=0.0))
    one = [[1.0] * 64, [1.0] * 64]
    first = g.run(one, n=64)[0]
    g.set_param("outGainDb", 12.0)
    after = g.run(one, n=64)[0]
    assert first == [1.0] * 64
    assert 1.0 < after[0] < 1.1 and all(b >= a for a, b in zip(after, after[1:]))


def test_precise_mode_outputs_the_pfft_audio_and_skips_the_cascade():
    g = make()
    set_params(g, fast_params())
    g.set_param("procMode", 1)
    g.H["procSm"] = 1.0                                                  # the crossfade has settled
    x = noise(6 * K)
    p = noise(6 * K, seed=9)
    gl_before = list(g.data("casGl"))
    out = np.zeros((6 * K, 2))
    L = pattern(6)
    for m in range(6):
        e = g.data("bkE")
        for i in range(B):
            e[i] = 10.0 ** (L[m, i] / 10.0)
        o = g.run([x[m * K:(m + 1) * K, 0].tolist(), x[m * K:(m + 1) * K, 1].tolist(), [0.0] * K, [0.0] * K,
                   p[m * K:(m + 1) * K, 0].tolist(), p[m * K:(m + 1) * K, 1].tolist()], n=K)
        out[m * K:(m + 1) * K] = np.array(o).T
        if m == 0:
            for i in range(B):
                g.data("bkEA")[i] = 0.0
    assert np.array_equal(out[K:], p[K:])
    assert max(abs(v) for v in g.data("rOut")) > 1.0                     # the control keeps running ...
    assert list(g.data("casGl")) == gl_before and g.history("casN") == 0   # ... the bells are not touched
    g.set_param("procMode", 0)                                           # back to Zero Latency: the cascade starts again
    g.run([[0.0] * (2 * K)] * 2, n=2 * K)
    assert g.history("casN") > 0
