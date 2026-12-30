"""Synthetic test signals for the tests and the live comparison (all stereo float64, 48 kHz, peak <= 0.9)."""
import numpy as np
from scipy import signal
from scipy.signal import lfilter

from smooth_dsp import peaking_coeffs

FS = 48000.0


def pink_noise(n, rng, rms=0.1):
    X = np.fft.rfft(rng.standard_normal(n))
    f = np.arange(len(X)); f[0] = 1
    X = X / np.sqrt(f); X[0] = 0
    x = np.fft.irfft(X, n)
    return x * rms / np.sqrt(np.mean(x ** 2))


def resonance_pink(n, f0=1000.0, gain_db=12.0, bw_oct=0.3, seed=0, rms=0.1, fs=FS):
    """(reference, resonant): independent stereo pink noise and the same noise through a peaking bell (the 'resonance')."""
    rng = np.random.default_rng(seed)
    ref = np.stack([pink_noise(n, rng, rms), pink_noise(n, rng, rms)], 1)
    b, a = peaking_coeffs(f0, gain_db, bw_oct, fs)
    return ref, lfilter(b, a, ref, axis=0)


def tone_scene(n, tones, rng, noise_rms=0.1):
    """Stereo pink noise plus steady sines, each 12 dB over the noise in its sixth octave."""
    x = np.stack([pink_noise(n, rng, noise_rms), pink_noise(n, rng, noise_rms)], 1)
    fr, p = signal.welch(x[:, 0], FS, nperseg=16384)
    t = np.arange(n) / FS
    for f in tones:
        psd = np.interp(f, fr, p)
        bw = f * (2 ** (1 / 12) - 2 ** (-1 / 12))
        A = np.sqrt(2 * psd * bw * 10 ** (12 / 10))
        x += A * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28))[:, None]
    return x
