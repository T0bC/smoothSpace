"""Measurement helpers for the prototype tests: band levels, pre-echo, null residual, spectral peak."""
import numpy as np
from scipy import signal

from smothe_dsp import band_centres


def band_levels_db(x, cfg, nperseg=32768):
    """Long-term power (dB re 1.0) of mono x in each of the cfg.B bands (band edges = centre * 2^(+-oct/2))."""
    fr, p = signal.welch(x, cfg.fs, nperseg=min(nperseg, len(x)), scaling='density')
    d = fr[1] - fr[0]
    cum = np.concatenate([[0.0], np.cumsum(p) * d])
    edges = np.concatenate([fr - d / 2, [fr[-1] + d / 2]])
    fc = band_centres(cfg)
    h = 2 ** (cfg.oct_per_band / 2)
    pw = np.interp(fc * h, edges, cum) - np.interp(fc / h, edges, cum)
    return 10 * np.log10(np.maximum(pw, 1e-30))


def spectrum_peak_hz(x, lo, hi, fs=48000.0):
    """Frequency of the largest Hann-windowed FFT peak of x inside [lo, hi] Hz."""
    n = 1 << int(np.ceil(np.log2(max(len(x), 16384))) + 1)
    X = np.abs(np.fft.rfft(x * np.hanning(len(x)), n))
    f = np.arange(len(X)) * fs / n
    m = (f >= lo) & (f <= hi)
    return float(f[m][np.argmax(X[m])])


def preecho_ms(y, onset, fs, thr_db=-50.0, max_ms=60.0):
    """Time (ms) before `onset` at which energy first exceeds thr_db below the global peak (1 ms peak blocks); 0 if none."""
    peak = np.max(np.abs(y))
    blk = int(round(fs * 1e-3))
    for k in range(int(max_ms), 0, -1):
        a = onset - k * blk
        if a < 0:
            continue
        if np.max(np.abs(y[a:a + blk])) > peak * 10 ** (thr_db / 20):
            return float(k)
    return 0.0


def null_residual_db(y, x, delay):
    """Peak |y[n + delay] - x[n]| in dBFS (1.0 = 0 dBFS)."""
    r = np.max(np.abs(y[delay:] - x[:len(x) - delay]))
    return 20 * np.log10(max(r, 1e-300))
