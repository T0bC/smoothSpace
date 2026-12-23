"""FFT apply chain with notch shapes and Delta, end to end offline: the real gen~ core (gen/main.genexpr, run by tools/genexpr_run.py)
writes ---gains, ---binmap and ---notchdb on a signal with steady tones; an INDEPENDENT numpy model of the pfft~ patch (STFT N 2048,
hop 512, Hann analysis + synthesis, divide by 1.5, Nyquist bin dropped, a frame [s, s + N) reads every buffer as gen~ left it at
sample s + N - 65, per-bin cut = interpolated band reduction + notch dB, gain = 10^(-cut / 20), Delta = 1 - gain, output delayed
N - 64) is compared with the prototype smothe_dsp.apply_precise fed with the core's undelayed per-tick reductions and notch slots.
Tolerance: RMS(model - prototype) / RMS(prototype) from 0.2 s on (frame starts are multiples of 512 = 16 ticks, so the whole-tick
delay rounding of the gain stream does not show; a read time off by 1024 samples gives -31.8 dB, notches missing -22 dB)."""
import numpy as np
import pytest

from smothe_gen import B, K, make, set_params
from smothe_dsp import Cfg, Params, apply_precise
from test_smothe_apply import FS, LAT, N, HOP, rel_err_db

BINS = N // 2
TOL_DB = -100.0                     # measured -180 dB: with the signal band-limited under Nyquist (the model drops that bin like pfft~) and the
TOL_DELTA_DB = -100.0               # frame starts on the tick grid, only float rounding is left; Delta measured -297 dB
TONES = (900.0, 2500.0, 6100.0)


def tone_signal(n, seed=3):
    """Pink noise (band-limited under 20 kHz) plus three steady sine tones 18 dB above the local noise: narrow peaks for the notches."""
    rng = np.random.default_rng(seed)
    f = np.fft.rfftfreq(n, 1 / FS)
    f[0] = f[1]
    pink = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) / np.sqrt(f), n)
    pink = np.fft.irfft(np.fft.rfft(pink) * (np.fft.rfftfreq(n, 1 / FS) < 20000.0), n)
    pink /= np.sqrt(np.mean(pink ** 2))
    t = np.arange(n) / FS
    tones = sum(0.35 * np.sin(2 * np.pi * fr * t + 0.7 * i) for i, fr in enumerate(TONES))
    return (pink + tones) * 0.1


def run_core(x, prm):
    """Run the core block by block (K samples = one tick, the buffers change at the last sample of a block); returns per-tick
    snapshots: gains (T, 60) as published, notch dB (T, 1024), undelayed rOut (T, 60), slot index / depth (T, 6), and the binmap."""
    g = make(FS)
    set_params(g, prm)
    g.set_buffer("gainsBuf", [[0.0] * (B + 6), [0.0] * (B + 6)])
    g.set_buffer("specBuf", [0.0] * (B * 6))
    g.set_buffer("binmapBuf", [[0.0] * BINS, [0.0] * BINS])
    g.set_buffer("notchBuf", [0.0] * BINS)
    g.set_buffer("metaBuf", [0.0] * 16)
    snap = {k: [] for k in ("gains", "notch", "rout", "sli", "sld")}
    xs = x.tolist()
    zero = [0.0] * K
    for c in range(len(x) // K):
        seg = xs[c * K:(c + 1) * K]
        g.run([seg, seg, zero, zero, zero, zero], n=K)
        snap["gains"].append(list(g.buffer("gainsBuf", 0)[:B]))
        snap["notch"].append(list(g.buffer("notchBuf")))
        snap["rout"].append(list(g.data("rOut")))
        snap["sli"].append(list(g.data("slI")))
        snap["sld"].append(list(g.data("slD")))
    out = {k: np.array(v) for k, v in snap.items()}
    out["lo"], out["fr"] = np.array(g.buffer("binmapBuf", 0)), np.array(g.buffer("binmapBuf", 1))
    return out


def pfft_model(x, c, delta=False, use_notch=True, read_shift=0):
    """The patch: per frame the band gains + notch dB as the buffers stood at sample s + N - 65 (+ read_shift), delta = 1 - gain."""
    n = len(x)
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
    frames = (n - 1 + N - HOP) // HOP + 1
    acc = np.zeros(frames * HOP + N)
    lo_i = c["lo"].astype(int)
    T = len(c["gains"])
    for j in range(frames):
        s = j * HOP - (N - HOP)
        seg = np.zeros(N)
        a, b = max(s, 0), min(s + N, n)
        seg[a - s:b - s] = x[a:b]
        m = (s + N - 65 + read_shift + 1) // K - 1                       # the last tick written at or before that sample
        gb = c["gains"][m] if 0 <= m < T else np.zeros(B)
        nd = c["notch"][m] if (0 <= m < T and use_notch) else np.zeros(BINS)
        cut = gb[lo_i] + c["fr"] * (gb[lo_i + 1] - gb[lo_i]) + nd
        gain = 10.0 ** (-cut / 20.0)
        if delta:
            gain = 1.0 - gain
        spec = np.fft.rfft(seg * w)
        spec[:BINS] *= gain
        spec[BINS] = 0.0
        acc[j * HOP:j * HOP + N] += np.fft.irfft(spec, N) * w
    nat = acc[N - HOP:N - HOP + n] / 1.5
    out = np.zeros(n)
    out[LAT:] = nat[:n - LAT]
    return out


def delayed(x):
    """Input delayed by the latency (zeros first)."""
    d = np.zeros_like(x)
    d[LAT:] = x[:len(x) - LAT]
    return d


@pytest.fixture(scope="module")
def tone_case():
    n = int(0.8 * FS) // K * K
    x = tone_signal(n)
    prm = Params(smooth=1.0, focus=0.5, nodes=[], notches=True, attack_ms=5.0, release_ms=120.0, max_cut=18.0)
    return x, run_core(x, prm)


def ref_output(x, c, notches=True):
    """Prototype apply_precise on the core's own undelayed reductions (+ slots)."""
    nt = (c["sli"], c["sld"]) if notches else None
    return apply_precise(np.stack([x, x], 1), c["rout"], Cfg(la_ms=5.0), notches=nt)[:, 0]


def test_the_core_engages_notches_on_the_tones(tone_case):
    x, c = tone_case
    assert (c["sld"] > 0).any(axis=1).sum() > 400 and c["sld"].max() > 6.0
    assert c["notch"].max() > 6.0
    late = c["sli"][-1][c["sld"][-1] > 0]
    fb = 20.0 * 1000.0 ** ((late + 0.5) / 60.0)
    for tone in TONES:
        assert np.min(np.abs(fb - tone)) < 0.03 * tone                    # a slot sits on every tone (within 3 %)


def test_chain_with_notches_matches_the_prototype_within_tolerance(tone_case):
    x, c = tone_case
    out = pfft_model(x, c)
    err = rel_err_db(out, ref_output(x, c), int(0.2 * FS))
    assert err < TOL_DB, err


def test_the_notches_matter_and_a_wrong_read_time_or_missing_buffer_is_caught(tone_case):
    x, c = tone_case
    ref = ref_output(x, c)
    start = int(0.2 * FS)
    good = rel_err_db(pfft_model(x, c), ref, start)
    assert rel_err_db(ref_output(x, c, notches=False), ref, start) > good + 6.0        # the prototype's notches change the output
    assert rel_err_db(pfft_model(x, c, use_notch=False), ref, start) > good + 6.0      # without ---notchdb the chain misses the reference
    assert rel_err_db(pfft_model(x, c, read_shift=1024), ref, start) > good + 6.0      # half a window late is clearly worse


def test_the_tones_are_cut_deeper_with_notches_than_without(tone_case):
    x, c = tone_case
    a, b = int(0.5 * FS), int(0.78 * FS)
    on, off = pfft_model(x, c), pfft_model(x, c, use_notch=False)
    w = np.hanning(b - a)
    f = np.fft.rfftfreq(b - a, 1 / FS)
    p = lambda y: sum(np.sum(np.abs(np.fft.rfft(y[a:b] * w))[np.abs(f - fr) < 60.0] ** 2) for fr in TONES)
    assert 10 * np.log10(p(off) / p(on)) > 1.5                            # more tone reduction from the notch shapes


def test_delta_is_the_delayed_input_minus_the_output(tone_case):
    x, c = tone_case
    out, dl = pfft_model(x, c), pfft_model(x, c, delta=True)
    assert np.sqrt(np.mean(dl[LAT + 2 * N:] ** 2)) > 0.01 * np.sqrt(np.mean(x ** 2))   # there is something cut
    err = rel_err_db(dl, delayed(x) - out, LAT + 2 * N)
    assert err < -120.0, err                                              # linear in the gain: float64 rounding only


def test_delta_chain_matches_the_prototype_delta_within_tolerance(tone_case):
    x, c = tone_case
    ref = delayed(x) - ref_output(x, c)
    err = rel_err_db(pfft_model(x, c, delta=True), ref, int(0.2 * FS))
    assert err < TOL_DELTA_DB, err


def test_no_cut_is_the_delayed_input_and_its_delta_is_silence():
    n = 12288
    x = tone_signal(n, seed=9)
    c = run_core(x, Params(smooth=0.0, nodes=[], notches=True))
    assert not c["gains"].any() and not c["notch"].any()
    out, dl = pfft_model(x, c), pfft_model(x, c, delta=True)
    a = LAT + 2 * N
    assert np.max(np.abs(out[a:] - x[a - LAT:n - LAT])) < 1e-9
    assert not dl[a:].any() or np.max(np.abs(dl[a:])) < 1e-12
