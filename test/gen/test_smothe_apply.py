"""FFT apply chain end to end, offline: the real gen~ core (gen/main.genexpr, run by tools/genexpr_run.py) writes the buffers
gainsBuf / binmapBuf; an INDEPENDENT numpy model of the pfft~ patch (STFT N 2048, hop 512, Hann analysis and synthesis, divide by 1.5,
Nyquist bin dropped like pfft~'s half spectrum, frame [s, s + N) reads the ---gains value gen~ wrote at s + N - 65, per-bin gain =
dbtoa(-(a + fraction * (b - a))) with a / b = the gains at the lower / lower + 1 band of the binmap, output delayed N - 64) is
compared with the prototype smothe_dsp.apply_precise fed with the core's own per-tick reductions.
Tolerance: relative error (RMS of the difference over the RMS of the prototype output) from the frame at 0.2 s on."""
import numpy as np
import pytest

from smothe_gen import B, K, make, set_params
from smothe_dsp import Cfg, Params, apply_precise

N, HOP, VEC = 2048, 512, 64
LAT = N - VEC
FS = 48000
SECONDS = 0.8
TOL_DB = -40.0                                      # model vs prototype; the gain-stream delay is rounded to whole ticks (<= 0.33 ms)


def make_signal(n, seed=11, fmax=None):
    """Pink noise (band-limited to fmax when given: the model drops the Nyquist bin like pfft~'s half spectrum) plus a gated +12 dB resonance (0.3 oct around 946 Hz, on from 0.35 s to 0.55 s): a cut that comes and goes."""
    rng = np.random.default_rng(seed)
    f = np.fft.rfftfreq(n, 1 / FS)
    f[0] = f[1]
    pink = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) / np.sqrt(f), n)
    res = np.exp(-0.5 * (np.log2(f / 946.0) / 0.15) ** 2)
    boost = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) / np.sqrt(f) * res * 3.0, n)
    gate = np.clip(np.interp(np.arange(n), [0.35 * FS, 0.36 * FS, 0.55 * FS, 0.56 * FS], [0, 1, 1, 0]), 0, 1)
    x = pink + boost * gate
    if fmax:
        x = np.fft.irfft(np.fft.rfft(x) * (np.fft.rfftfreq(n, 1 / FS) < fmax), n)
    return x / np.sqrt(np.mean(x ** 2)) * 0.1


def run_core(x, prm):
    """Run the gen~ program over x (mono -> both channels); returns per-sample gains history (n, 60), per-tick rOut (n / K, 60)
    and the binmap table (lower, fraction). The buffer is sampled right after every sample of a tick: 31 samples, then the tick sample."""
    n = len(x)
    g = make(FS)
    set_params(g, prm)
    g.set_buffer("gainsBuf", [[0.0] * (B + 6), [0.0] * (B + 6)])
    g.set_buffer("specBuf", [0.0] * (B * 6))
    g.set_buffer("binmapBuf", [[0.0] * (N // 2), [0.0] * (N // 2)])
    hist = np.zeros((n, B))
    rout = []
    xs = x.tolist()
    zero = [0.0] * K
    for c in range(n // K):
        seg = xs[c * K:(c + 1) * K]
        g.run([seg[:K - 1], seg[:K - 1], zero, zero, zero, zero], n=K - 1)
        hist[c * K:c * K + K - 1] = np.array(g.buffer("gainsBuf", 0)[:B])
        g.run([seg[K - 1:], seg[K - 1:], zero, zero, zero, zero], n=1)
        hist[c * K + K - 1] = np.array(g.buffer("gainsBuf", 0)[:B])
        rout.append(list(g.data("rOut")))
    return hist, np.array(rout), np.array(g.buffer("binmapBuf", 0)), np.array(g.buffer("binmapBuf", 1))


def pfft_model(x, hist, lo, fr, read_shift=0):
    """The patch: frame [s, s + N) of x, s = HOP * j - (N - HOP); gains read at s + N - 65 (+ read_shift for the sharpness check)."""
    n = len(x)
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
    frames = (n - 1 + N - HOP) // HOP + 1
    acc = np.zeros(frames * HOP + N)
    lo_i = lo.astype(int)
    for j in range(frames):
        s = j * HOP - (N - HOP)
        seg = np.zeros(N)
        a, b = max(s, 0), min(s + N, n)
        seg[a - s:b - s] = x[a:b]
        t = s + N - 65 + read_shift
        gb = hist[t] if 0 <= t < len(hist) else np.zeros(B)
        gdb = gb[lo_i] + fr * (gb[lo_i + 1] - gb[lo_i])                 # dB cut per bin, linear in the band index
        gain = 10.0 ** (-gdb / 20.0)
        spec = np.fft.rfft(seg * w)
        spec[:N // 2] *= gain
        spec[N // 2] = 0.0
        acc[j * HOP:j * HOP + N] += np.fft.irfft(spec, N) * w
    nat = acc[N - HOP:N - HOP + n] / 1.5                               # natural position = input time
    out = np.zeros(n)
    out[LAT:] = nat[:n - LAT]
    return out


def rel_err_db(y, ref, start):
    """RMS(y - ref) / RMS(ref) in dB over samples from `start`."""
    d = y[start:] - ref[start:]
    return 20 * np.log10(np.sqrt(np.mean(d ** 2)) / np.sqrt(np.mean(ref[start:] ** 2)))


@pytest.fixture(scope="module")
def resonance_case():
    n = int(SECONDS * FS) // K * K
    x = make_signal(n)
    prm = Params(smooth=1.0, focus=0.5, attack_ms=5.0, release_ms=120.0)
    hist, rout, lo, fr = run_core(x, prm)
    return x, hist, rout, lo, fr


def test_no_reduction_is_the_input_delayed_by_lat_p():
    n = 12288
    x = make_signal(n, seed=4, fmax=20000.0)
    hist, rout, lo, fr = run_core(x, Params(smooth=0.0))
    assert not hist.any()                                                 # no reduction anywhere
    out = pfft_model(x, hist, lo, fr)
    a = LAT + 2 * N                                                       # frames fully inside the signal (the zero-padded start has a Nyquist part)
    assert np.max(np.abs(out[a:] - x[a - LAT:n - LAT])) < 1e-9           # gain exactly 1: transparent up to float64 rounding
    assert np.abs(x).max() > 0.1 and not out[:LAT].any()


def test_cut_matches_the_prototype_apply_precise_within_tolerance(resonance_case):
    x, hist, rout, lo, fr = resonance_case
    assert rout.max() > 4.0                                               # the resonance is really cut
    out = pfft_model(x, hist, lo, fr)
    ref = apply_precise(np.stack([x, x], 1), rout, Cfg(la_ms=5.0))[:, 0]
    err = rel_err_db(out, ref, int(0.2 * FS))
    assert err < TOL_DB, err
    delayed = np.zeros_like(x)
    delayed[LAT:] = x[:len(x) - LAT]
    assert rel_err_db(delayed, ref, int(0.2 * FS)) > -20.0               # the cut changes the signal far more than the tolerance


def test_the_resonance_band_is_cut_while_the_gate_is_open(resonance_case):
    x, hist, rout, lo, fr = resonance_case
    out = pfft_model(x, hist, lo, fr)
    a, b = int(0.45 * FS), int(0.55 * FS)                                # gate open (+ 41 ms latency: compare with the delayed input)
    seg_in = x[a - LAT:b - LAT]
    seg_out = out[a:b]
    f = np.fft.rfftfreq(len(seg_in), 1 / FS)
    band = (f > 800) & (f < 1100)
    w = np.hanning(len(seg_in))
    p_in = np.sum(np.abs(np.fft.rfft(seg_in * w))[band] ** 2)
    p_out = np.sum(np.abs(np.fft.rfft(seg_out * w))[band] ** 2)
    assert 10 * np.log10(p_in / p_out) > 3.0                              # more than 3 dB cut around 946 Hz


def test_a_wrong_read_time_would_exceed_the_tolerance(resonance_case):
    x, hist, rout, lo, fr = resonance_case
    ref = apply_precise(np.stack([x, x], 1), rout, Cfg(la_ms=5.0))[:, 0]
    good = rel_err_db(pfft_model(x, hist, lo, fr), ref, int(0.2 * FS))
    bad = rel_err_db(pfft_model(x, hist, lo, fr, read_shift=1024), ref, int(0.2 * FS))
    assert bad > good + 6.0
