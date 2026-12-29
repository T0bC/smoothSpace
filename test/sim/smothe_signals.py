"""Synthetic test signals for the prototype (all stereo float64, 48 kHz, peak <= 0.9)."""
import numpy as np
from scipy import signal
from scipy.signal import lfilter

from smothe_dsp import peaking_coeffs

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


def _norm(x, peak=0.9):
    return x * (peak / np.max(np.abs(x)))


def _lp_sweep(x, f_lo, f_hi, lfo_hz, q, fs=FS, blk=128):
    """Time-varying RBJ low-pass (resonant), coefficients updated per block with state carry."""
    n = len(x); y = np.empty_like(x); zi = np.zeros((2, x.shape[1]))
    for s in range(0, n, blk):
        fc = np.sqrt(f_lo * f_hi) * (f_hi / f_lo) ** (0.5 * np.sin(2 * np.pi * lfo_hz * s / fs))
        w0 = 2 * np.pi * fc / fs; al = np.sin(w0) / (2 * q); c = np.cos(w0)
        b = np.array([(1 - c) / 2, 1 - c, (1 - c) / 2]) / (1 + al)
        a = np.array([1, -2 * c / (1 + al), (1 - al) / (1 + al)])
        y[s:s + blk], zi = lfilter(b, a, x[s:s + blk], axis=0, zi=zi)
    return y


def saw_pad(dur, fs=FS):
    """Detuned saw chord (A2 E3 A3 C#4, 3 voices each) through a slowly swept resonant low-pass."""
    n = int(dur * fs); t = np.arange(n) / fs
    x = np.zeros((n, 2))
    rng = np.random.default_rng(7)
    for f in [110.0, 164.81, 220.0, 277.18]:
        for cents, pan in [(-7, 0.2), (0, 0.5), (7, 0.8)]:
            ff = f * 2 ** (cents / 1200)
            v = 2 * ((ff * t + rng.uniform()) % 1.0) - 1
            x[:, 0] += v * (1 - pan); x[:, 1] += v * pan
    return _norm(_lp_sweep(x, 500.0, 3000.0, 0.15, 6.0, fs))


def sweep_noise(dur, f0=50.0, f1=10000.0, fs=FS):
    n = int(dur * fs); t = np.arange(n) / fs
    k = np.log(f1 / f0)
    s = 0.5 * np.sin(2 * np.pi * f0 * dur / k * (np.exp(t * k / dur) - 1))
    rng = np.random.default_rng(3)
    return _norm(np.stack([s + pink_noise(n, rng, 0.016), s + pink_noise(n, rng, 0.016)], 1))


def vocal(dur, fs=FS):
    """Vowel 'a'-like: harmonic source (gliding pitch + vibrato) into parallel formant resonators, plus breath noise."""
    n = int(dur * fs); t = np.arange(n) / fs
    f0 = (110 + 20 * t / dur) * (1 + 0.03 * np.sin(2 * np.pi * 5.0 * t))
    ph = 2 * np.pi * np.cumsum(f0) / fs
    src = np.zeros(n)
    for h in range(1, int(8000 / 110)):
        src += np.sin(h * ph) / h ** 1.3
    out = np.zeros(n)
    for fc, bw, g in [(700.0, 80.0, 1.0), (1220.0, 90.0, 0.5), (2600.0, 120.0, 0.25), (3500.0, 150.0, 0.12)]:
        w0 = 2 * np.pi * fc / fs; al = np.sin(w0) / (2 * fc / bw)
        out += g * lfilter([al, 0, -al], [1 + al, -2 * np.cos(w0), 1 - al], src)
    rng = np.random.default_rng(11)
    d = int(0.0003 * fs)
    return _norm(np.stack([out + 0.02 * rng.standard_normal(n) * out.std(),
                           np.roll(out, d) + 0.02 * rng.standard_normal(n) * out.std()], 1))


def kick_bass(dur, bpm=120.0, fs=FS):
    """(bass main, kick sidechain): kick on every beat (pitch drop 150 -> 50 Hz, 60 ms decay + click), legato sine bass."""
    n = int(dur * fs); beat = int(round(60.0 / bpm * fs))
    kick = np.zeros(n); bass = np.zeros(n)
    tk = np.arange(int(0.45 * fs)) / fs
    k = np.sin(2 * np.pi * np.cumsum(50 + 100 * np.exp(-tk / 0.03)) / fs) * np.exp(-tk / 0.06)
    k[:int(0.003 * fs)] += np.random.default_rng(5).standard_normal(int(0.003 * fs)) * 0.3
    notes = [55.0, 55.0, 82.41, 73.42]
    for b in range(int(np.ceil(n / beat))):
        s = b * beat
        e = min(s + len(k), n)
        kick[s:e] += k[:e - s]
        seg = np.arange(min(beat, n - s)) / fs
        env = np.minimum(1.0, seg / 0.005) * np.minimum(1.0, (seg[-1] - seg) / 0.01)
        f = notes[b % 4]
        bass[s:s + len(seg)] = (np.sin(2 * np.pi * f * seg) + 0.3 * np.sin(2 * np.pi * 2 * f * seg)) * env * 0.5
    kick *= 0.9 / np.max(np.abs(kick))
    return np.stack([bass * 0.9, bass * 0.9], 1), np.stack([kick, kick], 1)
