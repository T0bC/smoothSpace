"""gen/fft_engine.genexpr (per-bin Smooth and Space inside pfft~) on real STFT frames.
Expected values: the Python study model (smooth_bincurve, smooth_real.space_bins; one frame later, the engine applies
the previous frame's tables) and formulas derived by hand (time constants, node weights, limits)."""
import numpy as np
import pytest

from fft_engine_gen import BINS, N, Engine, run, spectra, bc
import smooth_dsp as sd
import smooth_real as real

FS = 48000.0
DF = FS / N
IN = slice(1, 854)                       # bins inside the default Range 20 Hz .. 20 kHz
TOL_DB = 0.02                            # engine against the model, dB


def tones(n, *parts, floor=1e-4, seed=1, sr=FS):
    """Stereo: sines (Hz, amplitude) on a faint noise floor."""
    t = np.arange(n) / sr
    m = sum(a * np.sin(2 * np.pi * f * t) for f, a in parts)
    return m[:, None] + floor * np.random.default_rng(seed).standard_normal((n, 2))


def pad(n):
    """Harmonic pad: 220 Hz saw-like partials."""
    return tones(n, *[(220.0 * h, 0.2 / h) for h in range(1, 30)], floor=2e-3)


def resonance(n):
    rng = np.random.default_rng(5)
    x = 0.02 * rng.standard_normal((n, 2))
    return x + 0.25 * np.sin(2 * np.pi * 1000.0 * np.arange(n) / FS)[:, None]


def bins_of(hz, sr=FS):
    return int(round(hz * N / sr))


def no_nyquist(x):
    """Spectra (.., N) as the engine passes them at unity gain: the Nyquist bin is output as zero."""
    y = np.array(x)
    y[..., N // 2] = 0
    return y


NEUTRAL = dict(smoothAmt=0, spaceAmt=0)
NO_NODES = dict(n1On=0, n6On=0)          # the two default shelves (the model has no nodes)


@pytest.mark.parametrize("params", [NEUTRAL, dict(smoothAmt=1, spaceAmt=1, mixAmt=0)])
def test_neutral_settings_pass_frames_bit_exact(params):
    r = run(resonance(3072), sc=pad(3072), **params)
    assert np.array_equal(r["outL"], no_nyquist(r["inL"])) and np.array_equal(r["outR"], no_nyquist(r["inR"]))
    assert np.abs(r["inL"]).max() > 1.0


def test_digital_silence_is_not_cut():
    r = run(np.zeros((3072, 2)), sc=np.zeros((3072, 2)), smoothAmt=1, spaceAmt=1)
    assert np.all(r["rs"] == 0.0) and np.all(r["rp"] == 0.0) and np.all(r["outL"] == 0.0)


def test_a_device_at_its_defaults_cuts_for_space_only_when_a_sidechain_sounds():
    x = pad(8192)
    for sc in (None, np.zeros((8192, 2))):                      # no sidechain routed, or a silent one
        r = run(x, sc=sc)
        assert np.all(r["rp"] == 0.0) and np.all(r["rd"] == 0.0)
    heard = run(x, sc=tones(8192, (200.0, 0.3), floor=1e-5))    # Space 50 % of Max Cut 12 dB at the sidechain peak
    assert heard["rd"][12, bins_of(200)] == pytest.approx(6.0, abs=0.01)


def test_nothing_leaks_nan_on_tiny_and_huge_input():
    x = np.concatenate([1e-30 * np.ones((2048, 2)), 100.0 * np.ones((2048, 2)), np.zeros((2048, 2))])
    r = run(x, sc=x, smoothAmt=1, spaceAmt=1)
    for k in ("outL", "outR", "S", "rs", "rp"):
        assert np.all(np.isfinite(r[k]))
    assert r["S"].max() > 0.0


@pytest.mark.parametrize("name,sig,params,model", [
    ("pad", pad, dict(smoothAmt=1), dict()),
    ("resonance", resonance, dict(smoothAmt=1), dict()),
    ("wide", resonance, dict(smoothAmt=0.6, spreadOct=2.0, focusAmt=1.0), dict(smooth=0.6, spread=2.0, focus=1.0)),
    ("boost", pad, dict(smoothAmt=-0.7, focusAmt=0.0), dict(smooth=-0.7, focus=0.0)),
])
def test_smooth_matches_model(name, sig, params, model):
    x = sig(6144)
    r = run(x, **params, **NO_NODES)
    ref = bc.run(x, offset_db=1.0, lag=1, **model)
    assert np.max(np.abs(r["S"][2:, IN] - ref["S"][1:-1, IN])) < TOL_DB
    assert np.max(np.abs(r["rs"][:, IN] - ref["r"][:, IN])) < TOL_DB
    assert np.abs(ref["r"][:, IN]).max() > 1.0
    gain = 10 ** (-r["rs"][-1, IN] / 20)
    assert np.allclose(r["outL"][-1, IN], r["inL"][-1, IN] * gain, rtol=1e-9)
    assert np.allclose(r["outR"][-1, IN], r["inR"][-1, IN] * gain, rtol=1e-9)


def test_upper_half_of_the_spectrum_mirrors_the_lower_gains():
    r = run(resonance(4096), smoothAmt=1)
    g = r["outL"][-1] / r["inL"][-1]
    assert np.allclose(g[1025:], g[1:1024][::-1], rtol=1e-9) and g.real.min() < 0.5


def test_reference_has_no_dip_at_a_peak():
    r = run(resonance(6144), smoothAmt=1)
    S, p = r["S"][-1], bins_of(1000)
    assert S[p] >= S[bins_of(1000 / 2 ** (1 / 3))] and S[p] >= S[bins_of(1000 * 2 ** (1 / 3))]
    assert np.all(S[p - 2:p + 3] > S[p] - 0.5)


@pytest.mark.parametrize("sc", [
    lambda n: tones(n, (200.0, 0.3), (800.0, 0.2), floor=1e-5),
    lambda n: tones(n, (65.0, 0.4), (130.0, 0.2), (195.0, 0.15), (260.0, 0.05), floor=1e-4),
])
@pytest.mark.parametrize("width", [0.0, 0.02, 0.25])
def test_space_matches_model(sc, width):
    swell = (0.55 + 0.45 * np.sin(2 * np.pi * 9.0 * np.arange(6144) / FS))[:, None]     # levels change frame by frame
    x, s = pad(6144), sc(6144) * swell
    r = run(x, sc=s, smoothAmt=0, spaceAmt=1, spaceWidthOct=width)
    ref = real.space_bins(s, x, space=1.0, max_cut=12.0, width_oct=width)
    assert np.max(np.abs(r["rp"][1:, IN] - ref[:-1, IN])) < TOL_DB
    assert np.all(r["rp"][0] == 0.0) and ref[:, IN].max() > 8.0


def noise_main(n):
    """Broadband main well above the presence gate in every bin."""
    return 0.1 * np.random.default_rng(1).standard_normal((n, 2))


def on_bins(n, *parts):
    """Stereo sines on exact FFT bins, parts = (bin, level in dB re full scale), nothing else."""
    t = np.arange(n) / FS
    x = sum(10 ** (db / 20) * np.sin(2 * np.pi * k * DF * t + k) for k, db in parts)
    return np.stack([x, x], 1)


def steady_space(sc, width, **kw):
    """Space cut per bin after it has settled on a steady sidechain (the short release forgets the onset)."""
    n = 30 * 512
    return run(noise_main(n), sc=sc(n), smoothAmt=0, spaceAmt=1, spaceWidthOct=width, spaceReleaseMs=10, **kw)["rp"][25]


def test_width_zero_is_the_rule_on_each_bin_own_level():
    # loudest partial -6 dB; the others 15, 9 and 21 dB under the line that falls 3 dB per octave from it
    levels = [(k, -6 - d - 3 * np.log2(k / 100)) for k, d in ((100, 0), (200, 15), (300, 9), (400, 21))]
    got = steady_space(lambda n: on_bins(n, *levels), 0.0)
    # Hann line spectrum after the 1-2-1 smoothing, relative to the peak bin: 1, 0.375/0.625, 0.0625/0.625
    lobe = {0: 0.0, 1: 10 * np.log10(0.6), 2: -10.0, 3: -200.0}
    for k, under_peak in ((100, 0.0), (200, 15.0), (300, 9.0), (400, 21.0)):
        for off in (-3, -2, -1, 0, 1, 2, 3):
            under = under_peak - lobe[abs(off)] - 3 * np.log2((k + off) / k)    # each bin is weighted at its own Hz
            t = np.clip((18.0 - under) / 6.0, 0, 1)
            assert got[k + off] == pytest.approx(12.0 * t * t * (3 - 2 * t), abs=0.01), (k, off)


def cut_bins(cut, min_db=6.0):
    return set(np.flatnonzero(cut >= min_db).tolist())


def test_width_widens_the_cut_around_a_single_partial():
    sine = lambda n: tones(n, (330.0, 0.5), floor=1e-7)
    narrow, wide = (cut_bins(steady_space(sine, w)) for w in (0.0, 0.25))     # Focus 100 %: 18 / 12 dB
    assert narrow and narrow < wide
    assert max(narrow) - min(narrow) <= 4                  # only the analysis main lobe
    assert set(range(bins_of(280), bins_of(390) + 1)) <= wide


def test_a_larger_width_never_cuts_a_bin_less():
    sc = lambda n: tones(n, (55.0, 0.3), (330.0, 0.2), (1234.0, 0.1), (3328.0, 0.15), floor=1e-4)
    cuts = [steady_space(sc, w) for w in (0.0, 0.01, 0.03, 0.083, 0.15, 0.25)]
    for a, b in zip(cuts, cuts[1:]):
        assert np.min(b - a) > -1e-9
    assert np.sum(cuts[-1] - cuts[0]) > 50.0


@pytest.mark.parametrize("width", [0.0, 0.01])
@pytest.mark.parametrize("hz", [55.0, 142 * DF])         # low partial; 3328 Hz lies between grid points 88 and 89
def test_a_single_partial_is_ducked_at_its_own_bins(hz, width):
    got = steady_space(lambda n: tones(n, (hz, 0.5), floor=1e-7), width)
    assert got[int(np.floor(hz / DF + 1e-9))] > 11.9 and got[int(np.ceil(hz / DF - 1e-9))] > 11.9


def test_turning_width_on_does_not_use_an_envelope_that_was_never_built():
    L, R = (a[4] for a in spectra(noise_main(4096)))
    Sc = spectra(on_bins(4096, (100, -6)))[0][4]                        # a frame wholly inside the signal
    e = Engine(smoothAmt=0, spaceAmt=1)
    for _ in range(8):
        e.frame(L, R, Sc)
    e.set(spaceWidthOct=0.25)
    first = e.frame(L, R, Sc)[2][2]
    later = [e.frame(L, R, Sc)[2][2] for _ in range(6)][-1]
    assert first[400] == 0.0 and later[400] == 0.0 and first[106] == 0.0 and later[106] > 11.0


def test_space_zero_skips_the_sidechain_analysis():
    """CPU: with Space 0 the sidechain level and envelope tables are not written; with Space on they are."""
    L, R = (a[4] for a in spectra(noise_main(4096)))                       # frames wholly inside the signal
    loud, other = (spectra(on_bins(4096, (k, -6)))[0][4] for k in (100, 300))
    e = Engine(smoothAmt=1, spaceAmt=0, spaceWidthOct=0.25)

    def tables(sc):
        for _ in range(4):
            e.frame(L, R, sc)
        return np.array(e.g.data("scWeightedDbTab")), np.array(e.g.data("envSc"))

    lv, env = tables(loud)
    assert not lv.any() and not env.any()
    e.set(spaceAmt=0.5)
    lv_on, env_on = tables(loud)
    assert lv_on[100] > -10.0 and env_on.max() > -10.0       # switched on: analysed
    e.set(spaceAmt=0)
    lv_off, env_off = tables(other)
    assert np.array_equal(lv_off, lv_on) and np.array_equal(env_off, env_on)     # off again: left as it was


@pytest.mark.parametrize("width", [0.0, 0.25])
def test_space_zero_ignores_sidechain_and_width(width):
    x = resonance(4096)
    a = run(x, smoothAmt=1)
    b = run(x, sc=pad(4096), smoothAmt=1, spaceAmt=0, spaceWidthOct=width)
    for key in ("outL", "outR", "S", "rs", "rp", "rd"):
        assert np.array_equal(a[key], b[key]), key


def test_space_cuts_only_near_the_prominent_sidechain_frequencies():
    r = run(pad(8192), sc=tones(8192, (200.0, 0.3), (1600.0, 0.3), (6000.0, 0.01), floor=1e-5),
            smoothAmt=0, spaceAmt=1, spaceAttackMs=0.5, spaceReleaseMs=10)
    rp = r["rp"][15]                                      # last frame that lies wholly inside the signal
    assert rp[bins_of(200)] > 11.0 and rp[bins_of(1600)] > 11.0
    for hz in (100, 500, 800, 3200, 6000, 10000):          # 6 kHz is 30 dB under the sidechain maximum
        assert rp[bins_of(hz)] == 0.0, hz


def test_space_needs_an_audible_sidechain():
    r = run(pad(6144), sc=tones(6144, (200.0, 1e-4), floor=1e-7), smoothAmt=0, spaceAmt=1)   # -80 dB
    assert np.all(r["rp"] == 0.0)


def test_total_cut_never_exceeds_max_cut():
    sig = resonance(8192)
    kw = dict(maxCutDb=6.0, attackMs=0.5, spaceAttackMs=0.5)
    alone_s = run(sig, smoothAmt=1, **kw)["rs"][-1][bins_of(1000)]
    alone_p = run(sig, sc=sig, smoothAmt=0, spaceAmt=1, **kw)["rp"][-1][bins_of(1000)]
    r = run(sig, sc=sig, smoothAmt=1, spaceAmt=1, **kw)
    total = r["rs"] + r["rp"]
    assert alone_s + alone_p > 9.0
    assert total.max() <= 6.0 + 1e-9 and total[-1, bins_of(1000)] > 5.99
    ratio = np.abs(r["outL"][:, IN]) / np.abs(r["inL"][:, IN])
    assert ratio.min() >= 10 ** (-6.0 / 20) - 1e-9


def test_delta_outputs_what_is_removed():
    x, s = resonance(4096), tones(4096, (400.0, 0.3))
    a = run(x, sc=s, smoothAmt=1, spaceAmt=1)
    d = run(x, sc=s, smoothAmt=1, spaceAmt=1, deltaOn=1)
    assert np.allclose(d["outL"], no_nyquist(a["inL"] - a["outL"]), atol=1e-9)
    assert np.allclose(d["outR"], no_nyquist(a["inR"] - a["outR"]), atol=1e-9)
    assert np.abs(d["outL"]).max() > 1.0


@pytest.mark.parametrize("sr", [44100, 48000, 96000])
def test_attack_and_release_per_hop_at_each_sample_rate(sr):
    f0 = 43 * sr / N
    main = tones(N, (f0, 0.3), floor=1e-3, sr=sr)
    L, R = (a[-1] for a in spectra(main))
    quiet = np.zeros(N, complex)
    e = Engine(sr, smoothAmt=0, spaceAmt=1, maxCutDb=12, spaceAttackMs=40, spaceReleaseMs=200)
    e.frame(L, R, quiet)
    e.frame(L, R, L)                                  # sidechain on: analysed, applied from the next frame
    got = [e.frame(L, R, L)[2][2][43] for _ in range(4)]
    a = np.exp(-512 / (sr * 0.040))
    assert np.allclose(got, [12 * (1 - a ** n) for n in range(1, 5)], atol=1e-6)
    e.frame(L, R, quiet)                              # still the loud table, one more attack step
    held = 12 * (1 - a ** 5)
    got = [e.frame(L, R, quiet)[2][2][43] for _ in range(3)]
    rel = np.exp(-512 / (sr * 0.200))
    assert np.allclose(got, [held * rel ** n for n in range(1, 4)], atol=1e-6)


def test_release_ends_in_exact_unity():
    e = Engine(smoothAmt=1, releaseMs=10)
    L, R = (a[-1] for a in spectra(resonance(4096)))
    for _ in range(4):
        e.frame(L, R, 0 * L)
    e.set(smoothAmt=0)
    for _ in range(14):
        a, b, d = e.frame(L, R, 0 * L)
    assert np.all(d[1] == 0.0) and np.array_equal(a, no_nyquist(L)) and np.array_equal(b, no_nyquist(R))


def steady(e, L, R, n=12):
    for _ in range(n):
        d = e.frame(L, R, 0 * L)[2]
    return d


def test_node_weights_scale_the_smooth_cut():
    x = resonance(4096)
    L, R = (a[7] for a in spectra(x))                     # a frame wholly inside the signal
    lv = bc.spectrum_levels(x)[7]
    S = bc.to_bins(bc.reference(bc.env_grid(lv), 1.0, 0.5, 3.0)) - 1.0
    e = Engine(smoothAmt=0.5, attackMs=0.5, releaseMs=10, n1On=0, n6On=0)
    steady(e, L, R)
    e.set(n3On=1, n3Type=1, n3Freq=1000, n3Amt=-0.75, n3Width=2.0, n5On=1, n5Type=2, n5Freq=3000, n5Amt=0.5, n5Width=1.0)
    got = steady(e, L, R)[1]
    f = np.arange(BINS) * DF
    nodes = [sd.Node(True, "bell", 1000.0, -0.75, 2.0), sd.Node(True, "high", 3000.0, 0.5, 1.0)]
    raw = np.clip(0.5 * sd.node_weights(nodes, np.maximum(f, 1e-3)) * sd.knee(lv - S, 1.5), -6, 12)
    a = np.pad(np.abs(raw), 1)
    want = np.maximum(np.maximum(a[:-2], a[1:-1]), a[2:])
    assert np.max(np.abs(got[IN] - want[IN])) < TOL_DB
    assert want[bins_of(1000)] > 1.0


@pytest.mark.parametrize("kind,code", [("low", 0), ("bell", 1), ("high", 2)])
@pytest.mark.parametrize("width", [0.25, 1.0, 3.0])
def test_node_shape_matches_the_model_weight_of_one_node(kind, code, width):
    g = Engine().g
    f = np.geomspace(20.0, 20000.0, 97)
    # amount 1 keeps 1 + shape inside the 0..2 clamp, so the weight minus 1 is the bare shape
    ref = sd.node_weights([sd.Node(True, kind, 700.0, 1.0, width)], f) - 1.0
    got = np.array([g.call("nodeShape", code, x, 700.0, width) for x in f])
    assert np.max(np.abs(got - ref)) < 1e-12


@pytest.mark.parametrize("nodes,params", [
    (sd.Params().nodes, {}),                                                     # the Param defaults
    ([sd.Node(True, "bell", 1000.0, 1.0, 1.0), sd.Node(True, "bell", 1000.0, 1.0, 1.0),
      sd.Node(True, "low", 60.0, -1.0, 1.0), sd.Node(True, "low", 60.0, -1.0, 1.0)],                    # overlap: clamped
     {f"n{i}{key}": v for i, node in enumerate([(1, 1000, 1), (1, 1000, 1), (0, 60, -1), (0, 60, -1), (1, 1000, 0),
                                                (1, 1000, 0)], 1)
      for key, v in zip(("On", "Type", "Freq", "Amt", "Width"), (int(i <= 4), node[0], node[1], node[2], 1.0))}),
], ids=["defaults", "overlap"])
def test_weight_table_matches_the_model_at_every_bin(nodes, params):
    e = Engine(**params)
    silence = np.zeros(N, complex)
    e.frame(silence, silence, silence)                                           # the table is built over one frame
    want = sd.node_weights(nodes, np.maximum(np.arange(BINS) * DF, 1e-3))
    got = np.array(e.g.data("wnode"))
    assert np.max(np.abs(got - want)) < 1e-12
    if params:
        assert got.max() == 2.0 and got.min() == 0.0


@pytest.mark.parametrize("sr", [44100, 48000, 96000])
def test_range_limits_cuts_to_the_bin_frequencies(sr):
    x = resonance(4096)
    r = run(x, sc=x, sr=sr, smoothAmt=1, spaceAmt=1, rangeLoHz=800, rangeHiHz=5000)
    f = np.arange(BINS) * sr / N
    out = (f < 800) | (f > 5000)
    total = r["rs"][-1] + r["rp"][-1]
    assert np.all(total[out] == 0.0) and total[~out].max() > 3.0
    assert np.array_equal(r["outL"][-1, :BINS][out], no_nyquist(r["inL"][-1])[:BINS][out])


@pytest.mark.parametrize("sr", [44100, 96000])
def test_reference_grid_follows_the_sample_rate(sr):
    """A flat spectrum gives a flat reference 1 dB under the level (soft top and mean agree) at every rate."""
    L = np.full(N, 512.0 * 0.1, complex)              # every bin -20 dB re full-scale sine (detail = power)
    e = Engine(sr, smoothAmt=1, **NO_NODES)
    d = steady(e, L, L)
    want = 10 * np.log10((0.1 * 512) ** 2 / (0.625 * 512 ** 2))
    f = np.arange(BINS) * sr / N
    seen = (f >= 20) & (f <= 20000)                       # the default Range
    assert np.allclose(d[0][seen], want - 1.0, atol=1e-6)
    assert np.allclose(d[1][seen], sd.knee(1.0, 1.5), atol=1e-6) and np.all(d[1][f > 20000] == 0.0)


@pytest.mark.parametrize("change", ["rate", "spread"])
def test_a_change_while_running_rebuilds_the_tables(change):
    """After a new sample rate / Spread the engine settles where a fresh engine with that setting settles."""
    x = tones(4096, (3000.0, 0.25), floor=0.02)          # 3 kHz at 48 kHz, 6 kHz (outside Range) at 96 kHz
    L, R = (a[7] for a in spectra(x))
    kw = dict(smoothAmt=1, releaseMs=10, rangeHiHz=5000)
    old = Engine(48000, **kw)
    before = steady(old, L, R)
    if change == "rate":
        old.g.data("metaBuf")[4] = 96000.0
        fresh = Engine(96000, **kw)
    else:
        old.set(spreadOct=2.5)
        fresh = Engine(48000, spreadOct=2.5, **kw)
    got, want = steady(old, L, R, 24), steady(fresh, L, R, 24)
    assert np.allclose(got, want, atol=1e-3) and np.abs(got - before).max() > 0.5


# Space reduction present in the sound (display ch 3): max(0, min(Space cut, total before Mix)) x Mix.
# The Space cut itself is measured independently: a run with Smooth 0 applies nothing but Space (ch 2 = total).
FAST = dict(attackMs=0.5, spaceAttackMs=0.5)


def test_duck_channel_is_the_full_space_cut_where_the_sum_hits_max_cut():
    sig, k = resonance(8192), bins_of(1000)
    kw = dict(maxCutDb=12.0, spaceAmt=0.75, **FAST)
    space = run(sig, sc=sig, smoothAmt=0, **kw)["rp"]
    r = run(sig, sc=sig, smoothAmt=1, **kw)
    assert space[-1, k] > 8.0 and r["rs"][-1, k] + space[-1, k] > 12.0 - 1e-6      # the two together exceed Max Cut
    assert r["rs"][-1, k] + r["rp"][-1, k] == pytest.approx(12.0, abs=1e-6)
    assert r["rp"][-1, k] < space[-1, k] - 1.0                                     # ch 2 keeps only the remainder
    assert r["rd"][-1, k] == pytest.approx(space[-1, k], abs=1e-9)
    total = r["rs"] + r["rp"]
    assert np.allclose(r["rd"], np.maximum(0, np.minimum(space, total)), atol=1e-9)
    # the output is the input times the gain of the total (ch 1 + ch 2), ch 3 does not enter
    assert np.allclose(r["outL"][:, IN], r["inL"][:, IN] * 10 ** (-total[:, IN] / 20), atol=1e-9)


def test_duck_channel_is_limited_to_the_total_under_a_smooth_boost():
    x, s = resonance(8192), pad(8192)
    space = run(x, sc=s, smoothAmt=0, spaceAmt=0.1, **FAST)["rp"]
    r = run(x, sc=s, smoothAmt=-1, spaceAmt=0.1, **FAST)
    total = r["rs"] + r["rp"]
    less = (space > 0.1) & (total < space - 0.5)               # the boost takes back part of the Space cut
    gone = (space > 0.1) & (total < 0)                          # or all of it
    assert less.sum() > 50 and gone.sum() > 50
    assert np.allclose(r["rd"], np.maximum(0, np.minimum(space, total)), atol=1e-9)
    assert np.all(r["rd"][gone] == 0.0)


def test_duck_channel_follows_mix():
    sig = resonance(8192)
    kw = dict(maxCutDb=6.0, smoothAmt=1, spaceAmt=1, **FAST)
    full, half = run(sig, sc=sig, **kw), run(sig, sc=sig, mixAmt=0.5, **kw)
    assert full["rd"].max() > 5.0
    assert np.allclose(half["rd"], 0.5 * full["rd"], atol=1e-9)


def test_duck_channel_is_zero_outside_range():
    x = resonance(4096)
    r = run(x, sc=x, smoothAmt=1, spaceAmt=1, rangeLoHz=800, rangeHiHz=5000)
    f = np.arange(BINS) * FS / N
    out = (f < 800) | (f > 5000)
    assert np.all(r["rd"][-1][out] == 0.0) and r["rd"][-1][~out].max() > 3.0


# Space compares the sidechain with a line that falls 3 dB per octave. FOCUS66 = what the patch sends at Space Focus 66 %.
FOCUS66 = dict(spaceNoneAtDb=28.2, spaceFullAtDb=16.08)


def smooth3(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def test_a_bass_saw_ducks_its_upper_harmonics():
    # partial h of a saw is 20 log10(h) under the root; 3 log2(h) of that is the natural fall, so h = 12..23
    # (640..1280 Hz) lies only 10..14 dB under the line: inside the full-ducking distance of 16.08 dB.
    # Against a flat line the same partials are 22..27 dB under the root: from 6 dB of cut down to none.
    saw = lambda n: tones(n, *[(55.0 * h, 0.5 / h) for h in range(1, 200)], floor=1e-6)
    got = steady_space(saw, 0.0, **FOCUS66)
    for h in range(12, 24):
        assert got[bins_of(55.0 * h)] == pytest.approx(12.0, abs=0.01), h


@pytest.mark.parametrize("width", [0.0, 0.01])
def test_sines_on_the_falling_line_are_ducked_equally(width):
    # bins 43 and 344 are 3 octaves apart, the upper sine 9 dB weaker: both on the line, both get the full cut.
    # No tolerance band (none from 6 dB under the line, full only on it), so any other slope shows.
    got = steady_space(lambda n: on_bins(n, (43, -6), (344, -15)), width, spaceNoneAtDb=6, spaceFullAtDb=0)
    assert got[43] == pytest.approx(12.0, abs=0.05) and got[344] == pytest.approx(got[43], abs=0.05)


@pytest.mark.parametrize("under,cut", [(22.14, 6.0), (25.17, 1.875), (31.0, 0.0)])
def test_a_sine_under_the_line_gets_the_smoothstep_of_its_distance(under, cut):
    # reference -6 dB at bin 32 (750 Hz); bin 256 is 3 octaves up, where the line is at -15 dB
    got = steady_space(lambda n: on_bins(n, (32, -6), (256, -15 - under)), 0.0, **FOCUS66)
    assert got[32] == pytest.approx(12.0, abs=0.01) and got[256] == pytest.approx(cut, abs=0.01)


def test_hiss_above_a_low_sine_is_not_ducked():
    # white noise whose bin levels are about -75 dB (level of white noise = its rms in dB - 23.3)
    hiss = 10 ** ((-75 + 23.3) / 20)
    got = steady_space(lambda n: tones(n, (50.0, 0.5), floor=hiss), 0.0, **FOCUS66)
    assert got[bins_of(50)] > 11.9 and np.all(got[bins_of(1000):] == 0.0)


@pytest.mark.parametrize("hz_bin", [4, 341])                      # 94 Hz and 8 kHz
def test_the_silence_gate_uses_the_unweighted_level(hz_bin):
    # a lone -55 dB sine sits half way through the -70..-40 dB gate, whatever its frequency
    got = steady_space(lambda n: on_bins(n, (hz_bin, -55)), 0.0)
    assert got[hz_bin] == pytest.approx(12.0 * smooth3(0.5), abs=0.01)


def weights(sr):
    return 3 * np.log2(np.maximum(np.arange(BINS) * sr / N, 40.0) / 1000.0)


@pytest.mark.parametrize("sr", [44100, 96000])
def test_the_weight_follows_hz_not_the_bin_number(sr):
    L = np.full(N, 512.0 * 0.1, complex)                        # every bin: the same level, -16 dB re full scale
    level = 10 * np.log10((0.1 * 512) ** 2 / (0.625 * 512 ** 2))
    e = Engine(sr, smoothAmt=0, spaceAmt=1)
    for new_sr in (sr, 48000, sr):                              # also across sample-rate changes while running
        e.g.data("metaBuf")[4] = float(new_sr)
        for _ in range(2):
            e.frame(L, L, L)
            assert np.allclose(e.g.data("scWeightedDbTab"), level + weights(new_sr), atol=1e-9), new_sr


@pytest.mark.parametrize("who", ["smooth", "space"])
def test_range_limits_smooth_and_space_each_on_its_own(who):
    peaks = tones(6144, (200.0, 0.2), (1600.0, 0.2), (8000.0, 0.2), floor=1e-3)
    if who == "smooth":
        args, key = dict(x=peaks, smoothAmt=1), "rs"
    else:
        args, key = dict(x=noise_main(6144), sc=peaks, smoothAmt=0, spaceAmt=1), "rp"
    full = run(**args)[key][-1]
    part = run(rangeLoHz=800, rangeHiHz=5000, **args)[key][-1]
    assert all(full[bins_of(hz)] > 3.0 for hz in (200, 1600, 8000))
    f = np.arange(BINS) * DF
    assert np.all(part[(f < 800) | (f > 5000)] == 0.0) and part[bins_of(1600)] > 3.0


# The loudest sidechain level (line and silence gate) is searched between the two range lines only.
NARROW = dict(spaceNoneAtDb=12, spaceFullAtDb=6)
LOUD_LOW = (55.0, 0.5)                                    # -6 dB
SOFT_MID = (1000.0, 10 ** (-39 / 20))                     # about 20 dB under the line through the 55 Hz sine


def test_a_loud_sine_below_range_low_does_not_count():
    sc = lambda n: tones(n, LOUD_LOW, SOFT_MID, floor=1e-7)
    k = bins_of(1000)
    assert steady_space(sc, 0.0, **NARROW)[k] == 0.0
    got = steady_space(sc, 0.0, rangeLoHz=300, **NARROW)
    assert got[k] == pytest.approx(12.0, abs=0.01) and got[bins_of(55)] == 0.0


@pytest.mark.parametrize("loud_hz,hi", [(5000.0, 2000), (22000.0, 20000)])
def test_a_loud_sine_above_range_high_does_not_count(loud_hz, hi):
    sc = lambda n: tones(n, (loud_hz, 0.5), (500.0, 10 ** (-33 / 20)), floor=1e-7)
    got = steady_space(sc, 0.0, rangeHiHz=hi, **NARROW)
    assert got[bins_of(500)] == pytest.approx(12.0, abs=0.01)


def test_a_range_holding_only_hiss_is_not_ducked_by_a_loud_bass_outside():
    hiss = 10 ** (-75 / 20)                               # rms -75 dB: far under the -70 dB silence gate
    got = steady_space(lambda n: tones(n, LOUD_LOW, floor=hiss), 0.0, rangeLoHz=2000)
    assert np.all(got == 0.0)


@pytest.mark.parametrize("line,value,level", [
    ("rangeLoHz", 102 * DF, -16.0),       # the line itself counts; 2 bins above a sine its lobe is 10 dB down
    ("rangeLoHz", 102 * DF + 0.1, None),  # just above bin 102: nothing left
    ("rangeHiHz", 98 * DF, -16.0),
    ("rangeHiHz", 98 * DF - 0.1, None),
])
def test_the_search_uses_exactly_the_bins_inside_the_lines(line, value, level):
    L = np.zeros(N, complex)
    Sc = spectra(on_bins(4096, (100, -6)))[0][4]
    e = Engine(smoothAmt=0, spaceAmt=1, **{line: value})
    for _ in range(2):
        e.frame(L, L, Sc)
    if level is None:
        assert e.g.history("rawMax") < -100 and e.g.history("scMax") < -100
    else:
        weighted = level + 3 * np.log2(value * 1.0 / 1000)      # value = the bin frequency
        assert e.g.history("rawMax") == pytest.approx(level, abs=1e-6)
        assert e.g.history("scMax") == pytest.approx(weighted, abs=1e-6)


def test_moving_range_low_past_the_loud_sine_fades_the_ducking_in_with_attack():
    main = spectra(noise_main(4096))[0][4]
    sc = spectra(tones(4096, LOUD_LOW, SOFT_MID, floor=1e-7))[0][4]
    e = Engine(smoothAmt=0, spaceAmt=1, spaceAttackMs=40, **NARROW)
    k = bins_of(1000)
    before = [e.frame(main, main, sc)[2][2][k] for _ in range(6)]
    e.set(rangeLoHz=300)
    got = [e.frame(main, main, sc)[2][2][k] for _ in range(6)]
    a = np.exp(-512 / (FS * 0.040))
    assert np.all(np.array(before) == 0.0)
    assert np.allclose(got, [12 * (1 - a ** n) for n in range(6)], atol=1e-6)    # first frame: the old loudest level


def test_a_range_narrower_than_one_bin_ducks_nothing():
    x, s = noise_main(4096), tones(4096, LOUD_LOW, (990.0, 0.5), floor=1e-3)
    r = run(x, sc=s, smoothAmt=0, spaceAmt=1, rangeLoHz=990, rangeHiHz=1000)
    assert np.array_equal(r["outL"], no_nyquist(r["inL"])) and np.array_equal(r["outR"], no_nyquist(r["inR"]))
    assert all(np.all(np.isfinite(r[key])) for key in ("rp", "rd", "S"))
    e = Engine(smoothAmt=0, spaceAmt=1, rangeLoHz=990, rangeHiHz=1000)
    L, Sc = spectra(x)[0][4], spectra(s)[0][4]
    for _ in range(3):
        e.frame(L, L, Sc)
    assert e.g.history("scMaxPrev") == -120 and e.g.history("rawMaxPrev") == -120


def test_smooth_inside_a_narrowed_range_is_the_same_as_with_the_full_range():
    x = tones(6144, (200.0, 0.2), (900.0, 0.2), (1600.0, 0.2), (8000.0, 0.2), floor=1e-3)
    full = run(x, smoothAmt=1)
    part = run(x, smoothAmt=1, rangeLoHz=800, rangeHiHz=5000)
    f = np.arange(BINS) * DF
    inside = (f >= 800) & (f <= 5000)
    assert np.array_equal(part["rs"][:, inside], full["rs"][:, inside])
    assert np.array_equal(part["S"], full["S"]) and full["rs"][-1, bins_of(900)] > 3.0


# ---------------------------------------------------------------- bad input samples (NaN / Inf / absurdly large)

BAD = [np.nan, np.inf, -np.inf, 1e12]
STATE_OUT = ("outL", "outR", "S", "rs", "rp", "rd")
SHORT = dict(smoothAmt=1, attackMs=0.5, releaseMs=10, spaceAttackMs=0.5, spaceReleaseMs=10)


def assert_finite(res, keys=STATE_OUT):
    for k in keys:
        assert np.all(np.isfinite(res[k])), (k, np.flatnonzero(~np.isfinite(res[k]).all(axis=-1)))


@pytest.mark.parametrize("space", [0.0, 0.5])
@pytest.mark.parametrize("where", ["main", "sidechain", "sidechain right"])
@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_one_bad_sample_does_not_stay_in_the_engine(bad, where, space):
    n = 24 * 512
    x, sc = resonance(n), tones(n, (200.0, 0.3), (1000.0, 0.3), floor=1e-5)
    hit_x, hit_sc = x.copy(), sc.copy()
    ch = 1 if where == "sidechain right" else 0
    (hit_x if where == "main" else hit_sc)[1000, ch] = bad
    good = run(x, sc=sc, spaceAmt=space, **SHORT)
    with np.errstate(invalid="ignore", over="ignore"):
        hit = run(hit_x, sc=hit_sc, spaceAmt=space, **SHORT)
        src = spectra(hit_x if where == "main" else hit_sc)[ch]
        broken = np.flatnonzero(~(np.abs(src) < 1e9).all(axis=1))
    assert broken.tolist() == [1, 2, 3, 4]                # the sample really is inside these frames
    assert good["rs"].max() > 1.0 and (space == 0 or good["rp"].max() > 1.0)

    assert_finite(hit)
    for out, ref in (("outL", "inL"), ("outR", "inR")):   # cuts only: nothing louder than the clean input
        assert np.abs(hit[out]).max() <= np.abs(good[ref]).max() * (1 + 1e-9)
    if where == "main":
        for part in (np.real, np.imag):                   # every broken value of the input comes out as silence
            lost = ~np.isfinite(part(hit["inL"]))
            assert lost.any() and np.all(part(hit["outL"])[lost] == 0.0)
    after = slice(broken[-1] + 12, None)                  # 10 ms release: more than 100 dB of forgetting
    assert len(good["outL"][after]) >= 8
    for k in STATE_OUT:
        assert np.allclose(hit[k][after], good[k][after], rtol=1e-6, atol=1e-3), k


def warm_engine(space, frames=8):
    """Engine after some steady frames, its twin that stays clean, and the frame (left, right, sidechain L, R)."""
    n = 4096
    L, R = (a[4] for a in spectra(resonance(n)))
    ScL, ScR = (a[4] for a in spectra(tones(n, (200.0, 0.3), (1000.0, 0.3), floor=1e-5)))
    engines = [Engine(spaceAmt=space, **SHORT) for _ in range(2)]
    for e in engines:
        for _ in range(frames):
            e.frame(L, R, ScL, ScR)
    return engines[0], engines[1], (L, R, ScL, ScR)


def assert_recovers(e, clean, frame):
    """Twelve more steady frames: every result finite, the last equals the engine that never saw the fault."""
    for _ in range(12):
        got, ref = e.frame(*frame), clean.frame(*frame)
        for a in got:
            assert np.all(np.isfinite(a))
    for a, b in zip(got, ref):
        assert np.allclose(a, b, rtol=1e-6, atol=1e-3)


@pytest.mark.parametrize("space", [0.0, 0.5])
@pytest.mark.parametrize("which", [0, 1, 2, 3], ids=["left", "right", "sidechain left", "sidechain right"])
@pytest.mark.parametrize("bad", BAD)
def test_bad_bins_are_silenced_and_forgotten(bad, which, space):
    e, clean, frame = warm_engine(space)
    hit = [a.copy() for a in frame]
    bins = [21, 43, 500, N - 43]
    hit[which][bins] = complex(bad, bad)
    out = e.frame(*hit)
    clean.frame(*frame)
    for a in out:
        assert np.all(np.isfinite(a))
    if which < 2:
        assert np.all(out[which][bins] == 0.0)
    assert_recovers(e, clean, frame)


@pytest.mark.parametrize("table", ["smoothCutState", "spaceCutState"])
def test_a_nan_in_a_cut_state_is_dropped(table):
    e, clean, frame = warm_engine(0.5)
    state = e.g.data(table)
    assert max(state) > 1.0                               # the state is in use
    state[:] = [np.nan] * len(state)
    assert_recovers(e, clean, frame)
    assert np.all(np.isfinite(e.g.data(table)))


# ---------------------------------------------------------------- wide and anti-phase signals (power of left and right)

def wave(n, hz, phase=0.0, amp=0.25):
    """Mono sine."""
    return amp * np.sin(2 * np.pi * hz * np.arange(n) / FS + phase)


def noise(n, seed=5):
    """Mono noise under the resonance."""
    return 0.02 * np.random.default_rng(seed).standard_normal(n)


def stereo(left, right):
    return np.stack([left, right], 1)


def test_an_inverted_main_side_is_cut_like_mono():
    n = 8192
    m = noise(n) + wave(n, 1000.0)
    sc = stereo(m, m)
    mono = run(stereo(m, m), sc=sc, smoothAmt=0.5, spaceAmt=0.5)
    anti = run(stereo(m, -m), sc=sc, smoothAmt=0.5, spaceAmt=0.5)
    k = bins_of(1000)
    assert mono["rs"][-1, k] > 5.0 and mono["rd"][-1, k] > 3.0
    for key in ("S", "rs", "rp", "rd"):
        assert np.allclose(anti[key], mono[key], atol=1e-9), key


def test_an_inverted_or_one_sided_sidechain_ducks_like_mono():
    n = 8192
    s = wave(n, 1000.0) + wave(n, 3000.0, amp=0.1)
    z = np.zeros(n)
    cut = {name: run(noise_main(n), sc=sc, smoothAmt=0, spaceAmt=1)["rp"]
           for name, sc in (("mono", stereo(s, s)), ("inverted", stereo(s, -s)),
                            ("left", stereo(s, z)), ("right", stereo(z, s)))}
    assert cut["mono"][-1, bins_of(1000)] > 11.0 and cut["mono"][-1, bins_of(3000)] > 6.0
    for name in ("inverted", "left", "right"):            # one side only is 3 dB quieter as a whole: same distances
        assert np.allclose(cut[name], cut["mono"], atol=1e-9), name


def test_different_sidechain_sides_are_both_heard():
    n = 8192
    got = run(noise_main(n), sc=stereo(wave(n, 500.0), wave(n, 4000.0)), smoothAmt=0, spaceAmt=1)["rp"][-1]
    assert got[bins_of(500)] > 11.0 and got[bins_of(4000)] > 11.0


@pytest.mark.parametrize("left,right", [
    pytest.param(lambda n: noise(n) + wave(n, 1000.0), lambda n: np.zeros(n), id="left only"),
    pytest.param(lambda n: noise(n) + wave(n, 1000.0), lambda n: noise(n) + wave(n, 1000.0, np.pi / 2),
                 id="90 degrees"),
    pytest.param(lambda n: noise(n) + wave(n, 1000.0), lambda n: noise(n) - wave(n, 1000.0),
                 id="anti-phase over mono noise"),
])
def test_a_wide_resonance_is_cut(left, right):
    x = stereo(left(8192), right(8192))
    r = run(x, smoothAmt=0.5, **NO_NODES)
    ref = bc.run(x, smooth=0.5, offset_db=1.0, lag=1)
    assert np.max(np.abs(r["rs"][:, IN] - ref["r"][:, IN])) < TOL_DB
    assert r["rs"][-1, bins_of(1000)] > 5.0              # half of the about 10 dB overshoot at Smooth 50 %


def test_left_and_right_get_the_same_gain():
    n = 8192
    x = stereo(noise(n, 1) + wave(n, 1000.0), noise(n, 2) - wave(n, 1000.0) + wave(n, 3000.0))
    r = run(x, sc=stereo(wave(n, 500.0), wave(n, 3000.0)), smoothAmt=0.5, spaceAmt=0.5)
    assert np.allclose(r["outL"] * r["inR"], r["outR"] * r["inL"], atol=1e-7)
    for hz in (1000, 3000):
        k = bins_of(hz)
        total = r["rs"][-1, k] + r["rp"][-1, k]
        assert total > 3.0
        assert np.abs(r["outR"][-1, k] / r["inR"][-1, k]) == pytest.approx(10 ** (-total / 20), rel=1e-9)


CROSSED = dict(rangeLoHz=5000, rangeHiHz=1000)
SORTED = dict(rangeLoHz=1000, rangeHiHz=5000)


@pytest.mark.parametrize("who", ["smooth", "space"])
def test_crossed_range_lines_process_the_band_between_them(who):
    # main: sines below, inside and above the band; sidechain: the loudest sine below it, two inside
    x = tones(6144, (300.0, 0.2), (2000.0, 0.2), (9000.0, 0.2), floor=1e-3)
    if who == "smooth":
        sc, params, table = None, dict(smoothAmt=1, spaceAmt=0), "rs"
    else:
        sc = tones(6144, (300.0, 0.5), (2000.0, 0.05), (3000.0, 0.02), floor=1e-5)
        params, table = dict(smoothAmt=0, spaceAmt=1), "rp"
    a, b = run(x, sc=sc, **params, **CROSSED), run(x, sc=sc, **params, **SORTED)
    for key in ("outL", "outR", "S", "rs", "rp", "rd"):
        assert np.array_equal(a[key], b[key]), key
    f = np.arange(BINS) * DF
    inside = (f >= 1000) & (f <= 5000)
    assert a[table][-1][inside].max() > 6.0 and a[table][-1][bins_of(2000)] > 3.0
    assert np.all(a[table][:, ~inside] == 0.0)


@pytest.mark.parametrize("space,width", [(0.0, 0.0), (1.0, 0.1)])
def test_the_grid_width_is_zero_while_space_is_off(space, width):
    L = spectra(noise_main(4096))[0][4]
    e = Engine(spaceAmt=space, spaceWidthOct=0.1)
    e.frame(L, L, L)
    assert e.g.history("envWidthOct") == width


# ---- changes while the engine runs, limits and thresholds

def tone_frame(sr=FS):
    """One spectrum holding a sine on bin 43 over a faint noise floor."""
    return spectra(tones(N, (43 * sr / N, 0.3), floor=1e-3, sr=sr))[0][-1]


def coef_left(ms, sr=FS):
    """Share of the distance to the target left after one hop with time constant ms."""
    return np.exp(-512 / (sr * ms * 0.001))


@pytest.mark.parametrize("name,ch", [("attackMs", 1), ("releaseMs", 1), ("spaceAttackMs", 2), ("spaceReleaseMs", 2)])
def test_one_time_constant_changed_alone_applies_while_running(name, ch):
    """After only this time Param changes, the cut moves by the new one-pole factor per hop."""
    space, attack = name.startswith("space"), "ttack" in name
    L = tone_frame()
    quiet = 0 * L
    fast = dict(attackMs=0.5, spaceAttackMs=0.5, releaseMs=10, spaceReleaseMs=10)
    on = dict(smoothAmt=0, spaceAmt=1) if space else dict(smoothAmt=1, spaceAmt=0)
    ref = Engine(**on, **fast)
    for _ in range(4):
        full = ref.frame(L, L, L)[2][ch][43]
    assert full > 2.0
    e = Engine(**{**on, **fast, name: 0.5 if not attack else 300})
    sc = L if space else quiet
    if not attack:                                        # reach the full cut, then take the cause away
        for _ in range(4):
            e.frame(L, L, sc)
        e.set(**{name: 4000})
        if space:
            sc = quiet
        else:
            e.set(smoothAmt=0)
    target = full if attack else 0.0
    for _ in range(3):
        prev = e.frame(L, L, sc)[2][ch][43]
    e.set(**{name: 40})
    for _ in range(3):
        got = e.frame(L, L, sc)[2][ch][43]
        assert got == pytest.approx(target + (prev - target) * coef_left(40), abs=1e-6)
        assert abs(got - target) > 0.01
        prev = got


def test_time_constants_follow_a_sample_rate_change_while_running():
    """A new rate in the meta buffer changes the per-hop factors of Smooth and Space."""
    L = tone_frame()
    e = Engine(smoothAmt=1, spaceAmt=0.25, maxCutDb=24, attackMs=0.5, spaceAttackMs=0.5, releaseMs=2000,
               spaceReleaseMs=1000)
    for _ in range(4):
        e.frame(L, L, L)
    e.set(smoothAmt=0)
    for _ in range(3):
        d = e.frame(L, L, 0 * L)[2]
    e.g.data("metaBuf")[4] = 96000.0
    for _ in range(3):
        prev, d = d, e.frame(L, L, 0 * L)[2]
        assert d[1][43] == pytest.approx(prev[1][43] * coef_left(2000, 96000), abs=1e-6)
        assert d[2][43] == pytest.approx(prev[2][43] * coef_left(1000, 96000), abs=1e-6)
        assert d[1][43] > 1.0 and d[2][43] > 1.0


def test_reference_after_a_spread_change_is_that_of_a_fresh_engine():
    """Nothing of the wider kernel is left when Spread becomes smaller."""
    L = spectra(tones(N, (1000.0, 0.5), floor=1e-5))[0][-1]
    old, fresh = Engine(spreadOct=3), Engine(spreadOct=0.25)
    steady(old, L, L, 3)
    old.set(spreadOct=0.25)
    assert np.allclose(steady(old, L, L, 3)[0], steady(fresh, L, L, 3)[0], rtol=0, atol=1e-10)


def test_reference_of_a_quiet_frame_does_not_depend_on_a_loud_one_before():
    """100 dB level drop: the reference is that of an engine which never saw the loud part."""
    loud = spectra(tones(N, (1000.0, 0.5), floor=1e-2))[0][-1]
    quiet = loud * 1e-5
    old, fresh = Engine(), Engine()
    before = steady(old, loud, loud, 3)[0]
    got, want = steady(old, quiet, quiet, 3)[0], steady(fresh, quiet, quiet, 3)[0]
    assert np.abs(before - got).max() > 80.0
    assert np.allclose(got, want, rtol=0, atol=1e-6)


def six_nodes(on):
    """Six nodes whose Freq, Amount and Width all differ; neighbours differ in Type."""
    rows = zip(on, (0, 1, 2, 0, 1, 2), (90.0, 250.0, 700.0, 2000.0, 5000.0, 12000.0),
               (0.11, 0.23, -0.35, 0.47, -0.19, 0.29), (0.4, 0.7, 1.1, 1.6, 2.3, 3.1))
    return {f"n{i}{key}": v for i, row in enumerate(rows, 1) for key, v in zip(("On", "Type", "Freq", "Amt", "Width"), row)}


def formula_weights(p, sr=FS):
    """Weight per bin from the node Params by the study model's node formula."""
    nodes = [sd.Node(bool(p[f"n{i}On"]), ("low", "bell", "high")[int(p[f"n{i}Type"])], p[f"n{i}Freq"], p[f"n{i}Amt"],
                     p[f"n{i}Width"]) for i in range(1, 7)]
    return sd.node_weights(nodes, np.maximum(np.arange(BINS) * sr / N, 1e-3))


def weights_after_a_frame(e):
    """Run one silent frame and copy the node weight table."""
    z = np.zeros(N, complex)
    e.frame(z, z, z)
    return np.array(e.g.data("wnode"))


@pytest.mark.parametrize("on", [(1, 1, 1, 1, 1, 1), (1, 0, 1, 0, 1, 0)], ids=["all_on", "every_other"])
def test_each_of_the_thirty_node_values_reaches_its_own_node(on):
    """Six distinct nodes give the weight table of the formula, with all on and with every other one off."""
    p = six_nodes(on)
    want = formula_weights(p)
    assert want.min() > 0.0 and want.max() < 2.0          # no clamp hides a value
    assert np.max(np.abs(weights_after_a_frame(Engine(**p)) - want)) < 1e-12


def test_every_node_param_changed_alone_rebuilds_the_weights():
    """Each of the 30 node Params, changed by itself while running, shows in the next table."""
    p = six_nodes((1,) * 6)
    e = Engine(**p)
    old = weights_after_a_frame(e)
    new = dict(On=lambda v: 0, Type=lambda v: (v + 1) % 3, Freq=lambda v: v * 1.3, Amt=lambda v: v + 0.1,
               Width=lambda v: v * 1.2)
    for i in range(1, 7):
        for key in ("Type", "Freq", "Amt", "Width", "On"):
            name = f"n{i}{key}"
            p[name] = new[key](p[name])
            e.set(**{name: p[name]})
            got, want = weights_after_a_frame(e), formula_weights(p)
            assert np.abs(want - old).max() > 1e-3, name
            assert np.max(np.abs(got - want)) < 1e-12, name
            old = want


def test_tables_are_built_only_after_a_change():
    """A value written into a table by hand survives frames without a change and is replaced after one."""
    e = Engine()
    weights_after_a_frame(e)
    names = ("wnode", "gridPos", "scTilt")
    built = [e.g.data(n)[300] for n in names]
    for change in (lambda: e.set(n1Amt=0.0, n3Freq=900.0), lambda: e.g.data("metaBuf").__setitem__(4, 48001.0)):
        for n in names:
            e.g.data(n)[300] = 7.25
        weights_after_a_frame(e)
        weights_after_a_frame(e)
        assert [e.g.data(n)[300] for n in names] == [7.25] * 3
        change()
        weights_after_a_frame(e)
        assert [e.g.data(n)[300] for n in names] == pytest.approx(built, abs=1e-3)


@pytest.mark.parametrize("sign,limit,before,after", [(1, "maxCutDb", 24.0, 2.0), (-1, "maxBoostDb", 12.0, 1.0)])
def test_a_lowered_limit_holds_in_the_next_frame(sign, limit, before, after):
    """A held cut or boost above the new limit is applied and displayed at the limit at once."""
    L = tone_frame()
    e = Engine(smoothAmt=sign, attackMs=0.5, releaseMs=5000, **{limit: before})
    d = steady(e, L, L, 4)
    assert sign * d[1][43] > after + 1.0
    e.set(**{limit: after})
    outL, _, d = e.frame(L, L, 0 * L)
    assert np.max(sign * d[1]) == pytest.approx(after) and sign * d[1][43] == pytest.approx(after)
    assert np.all(d[2] == 0.0)
    assert abs(outL[43] / L[43]) == pytest.approx(10 ** (-sign * after / 20))


@pytest.mark.parametrize("sign,limit,low,high", [(1, "maxCutDb", 2.0, 24.0), (-1, "maxBoostDb", 1.0, 12.0)])
def test_the_smooth_state_does_not_run_past_the_limit(sign, limit, low, high):
    """After the limit is raised the cut attacks from the old limit, not from an unlimited hidden value."""
    L = tone_frame()
    full = sign * steady(Engine(smoothAmt=sign, attackMs=0.5, **{limit: high}), L, L, 4)[1][43]
    e = Engine(smoothAmt=sign, attackMs=0.5, **{limit: low})
    steady(e, L, L, 4)
    e.set(attackMs=500, **{limit: high})
    got = sign * e.frame(L, L, 0 * L)[2][1][43]
    assert full > low + 1.0
    assert got == pytest.approx(low + (full - low) * (1 - coef_left(500)), abs=1e-6)


def flat_frame(db):
    """Every bin at the same detail level, dB re a full-scale sine."""
    return np.full(N, np.sqrt(163840.0 * 10 ** (db / 10)), complex)


@pytest.mark.parametrize("db,cut", [(-109.9, sd.knee(1.0, 1.5)), (-110.1, 0.0)])
def test_nothing_is_cut_under_minus_110_db(db, cut):
    """A flat spectrum lies 1 dB over its reference; just under -110 dB the knee is not applied."""
    L = flat_frame(db)
    d = steady(Engine(smoothAmt=1, attackMs=0.5, **NO_NODES), L, L, 4)
    assert np.allclose(d[0][1:854], db - 1.0, atol=1e-6)
    assert np.allclose(d[1][1:854], cut, atol=1e-6)


@pytest.mark.parametrize("lo,hi", [(40, 48), (48, 40)])
def test_bins_exactly_on_the_range_lines_are_processed(lo, hi):
    """Range lines on bin frequencies include those bins and no neighbour, in either order."""
    L = flat_frame(-20)
    d = steady(Engine(smoothAmt=1, rangeLoHz=lo * DF, rangeHiHz=hi * DF, **NO_NODES), L, L, 3)
    assert np.flatnonzero(d[1]).tolist() == list(range(40, 49))


def test_a_sample_rate_of_zero_counts_as_48000():
    """An unwritten meta buffer behaves like one holding 48000."""
    L = tone_frame()
    unset, ref = Engine(smoothAmt=1, spaceAmt=1), Engine(48000, smoothAmt=1, spaceAmt=1)
    unset.g.data("metaBuf")[4] = 0.0
    got, want = steady(unset, L, L, 3), steady(ref, L, L, 3)
    for _ in range(3):
        a, b = unset.frame(L, L, L), ref.frame(L, L, L)
        assert np.array_equal(a[0], b[0]) and np.array_equal(a[2], b[2])
    assert np.array_equal(got, want) and b[2][1][43] > 1.0 and b[2][2][43] > 1.0


def test_space_stays_a_threshold_when_full_is_set_beyond_none():
    """With spaceFullAtDb above spaceNoneAtDb the two thresholds meet 0.1 dB apart: full above, nothing below."""
    levels = [(k, -6 - d - 3 * np.log2(k / 100)) for k, d in ((100, 0), (200, 6), (300, 18))]
    got = steady_space(lambda n: on_bins(n, *levels), 0.0, spaceNoneAtDb=12, spaceFullAtDb=24)
    assert got[100] == pytest.approx(12.0) and got[200] == pytest.approx(12.0) and got[300] == 0.0


@pytest.mark.parametrize("state,target,rising,want", [
    (2.0, 10.0, 1, 4.0),           # rising: a quarter of the way (attack coefficient 0.25)
    (10.0, 2.0, 0, 9.0),           # falling: an eighth of the way (release coefficient 0.125)
    (-6.0, 2.0, 0, -5.0),          # the caller's choice counts, not the direction of the values
    (5.0, 5.0001, 1, 5.000025),    # 75e-6 dB left after the step: lands on the target
    (5.0, 5.001, 1, 5.00025),      # 750e-6 dB left: keeps following
])
def test_follow_step_is_one_attack_or_release_step_with_a_snap(state, target, rising, want):
    got = Engine().g.call("followStep", state, target, rising, 0.25, 0.125)
    assert got == pytest.approx(target if abs(target - want) < 1e-4 else want, abs=1e-12)


@pytest.mark.parametrize("left,centre,right,want", [
    (163840.0, 163840.0, 163840.0, 0.0),       # full-scale power in all three bins
    (0.0, 163840.0, 0.0, -3.010299956639812),  # weights 1/4 1/2 1/4: half
    (163840.0, 0.0, 0.0, -6.020599913279624),   # a quarter
    (0.0, 0.0, 16384.0, -16.020599913279625),  # a quarter of a tenth
    (0.0, 0.0, 0.0, -120.0),                   # floor 1e-12
])
def test_detail_level_is_the_1_2_1_mean_in_db(left, centre, right, want):
    got = Engine().g.call("detailDb", left, centre, right, 163840.0)
    assert got == pytest.approx(want, abs=1e-9)


@pytest.mark.parametrize("delta", [0, 1])
@pytest.mark.parametrize("sr,smooth", [(48000, 0), (32000, 1)])     # 32 kHz: bins up to Nyquist lie inside the range
def test_the_nyquist_bin_is_output_as_zero(sr, smooth, delta):
    """pfft~ (full spectrum) folds the real part of bin 1024 onto bin 0, so half the sample rate would come back as
    very low frequencies. Every other bin keeps its gain."""
    rng = np.random.default_rng(7)
    L, R, Sc = (100 * (rng.standard_normal(N) + 1j * rng.standard_normal(N)) for _ in range(3))
    L[1024] = R[1024] = 40000 + 30000j                                # a peak at Nyquist, which Smooth cuts
    e = Engine(sr, smoothAmt=smooth, spaceAmt=0, deltaOn=delta)
    for _ in range(6):
        outL, outR, disp = e.frame(L, R, Sc)
    assert np.abs([L[1024].real, L[1024].imag, R[1024].real, R[1024].imag]).min() > 1.0
    assert [outL[1024].real, outL[1024].imag, outR[1024].real, outR[1024].imag] == [0.0, 0.0, 0.0, 0.0]
    for k, table_bin in ((1023, 1023), (1025, 1023), (0, 0), (512, 512)):
        gain = 10 ** (-(disp[1][table_bin] + disp[2][table_bin]) / 20)
        mul = 1 - gain if delta else gain
        assert outL[k] == pytest.approx(L[k] * mul, rel=1e-12, abs=1e-9), k
        assert outR[k] == pytest.approx(R[k] * mul, rel=1e-12, abs=1e-9), k
    if smooth:
        assert disp[1][1023] > 3.0 and disp[1][1024] > 3.0                                   # the gains checked above are not all 1
