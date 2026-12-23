"""Helpers for the real-material study: Space activity rules, resonance search, loudness, third-octave levels, WAV out."""
import wave

import numpy as np
from scipy.signal import lfilter

import smothe_bincurve as bc
import smothe_dsp as sd

FS = 48000.0


def _smoothstep(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def act_selfmax(Lsc, L, zero_db=24.0, full_db=9.0):
    """Space activity by sidechain prominence: 0 at zero_db under the sidechain's loudest band (same tick), 1 from
    full_db under it; times today's absolute gate and main presence (silence does nothing)."""
    under = Lsc.max(-1, keepdims=True) - Lsc
    return _smoothstep((zero_db - under) / (zero_db - full_db)) * sd.space_f(Lsc, L)


def act_vsmain(Lsc, L, lo_db=-12.0, hi_db=6.0):
    """Space activity by sidechain level relative to the main level in the same band; times today's gates."""
    return _smoothstep((Lsc - L - lo_db) / (hi_db - lo_db)) * sd.space_f(Lsc, L)


def space_bins(sc, main, space=1.0, max_cut=12.0, zero_db=18.0, full_db=12.0, attack_ms=10.0, release_ms=100.0):
    """Space from FFT frames: act_selfmax on the 1/12 octave peak envelope of the sidechain -> cut dB (F, 1025)."""
    Lsc, L = bc.spectrum_levels(sc), bc.spectrum_levels(main)
    under = Lsc.max(-1, keepdims=True) - bc.env_grid(Lsc, floor_db=60.0, half_oct=1 / 12, min_hz=30.0)
    act = _smoothstep((zero_db - under) / (zero_db - full_db)) * _smoothstep((Lsc.max(-1, keepdims=True) + 70) / 30)
    a = bc.to_bins(act) * _smoothstep((L + 85) / 15)
    return sd.ar_filter(space * max_cut * a, attack_ms, release_ms, bc.HOP, FS)


def resonances(m, min_db=6.0, n=16384, floor_db=40.0):
    """Partials of the long-term spectrum standing min_db over the median of the neighbouring partials
    (+-3 on each side) -> [(Hz, dB)]."""
    fr = np.lib.stride_tricks.sliding_window_view(m, n)[::n // 4] * np.hanning(n)
    L = 10 * np.log10((np.abs(np.fft.rfft(fr)) ** 2).mean(0) + 1e-20)
    pk = [k for k in range(8, len(L) - 8) if L[k] == L[k - 6:k + 7].max() and L[k] > L.max() - floor_db]
    out = []
    for i, k in enumerate(pk):
        near = [L[j] for j in pk[max(i - 3, 0):i] + pk[i + 1:i + 4]]
        if len(near) >= 4 and L[k] - np.median(near) >= min_db:
            out.append((k * FS / n, float(L[k] - np.median(near))))
    return out


def loudness(x):
    """K-weighted (ITU-R BS.1770, 48 kHz) ungated loudness of stereo x, LKFS."""
    y = lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], x, axis=0)
    y = lfilter([1.0, -2.0, 1.0], [1, -1.99004745483398, 0.99007225036621], y, axis=0)
    return float(-0.691 + 10 * np.log10(np.sum(np.mean(y ** 2, 0)) + 1e-20))


def level_match(sigs, ref, peak=0.89):
    """Bring every signal to the loudness of sigs[ref], then one common gain if any peak would exceed `peak`."""
    t = loudness(sigs[ref])
    out = {k: v * 10 ** ((t - loudness(v)) / 20) for k, v in sigs.items()}
    g = min(1.0, peak / max(np.abs(v).max() for v in out.values()))
    return {k: v * g for k, v in out.items()}


def write_wav24(path, x):
    """Stereo float (n, 2) -> 48 kHz 24 bit PCM."""
    i = np.clip(np.round(x * 2 ** 23), -2 ** 23, 2 ** 23 - 1).astype('<i4')
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(x.shape[1]); w.setsampwidth(3); w.setframerate(int(FS))
        w.writeframes(i.reshape(-1, 1).view(np.uint8)[:, :3].tobytes())


def third_oct(x, n=8192):
    """(centre Hz, long-term power) per third octave 50 Hz..12.8 kHz, both channels."""
    f = np.arange(n // 2 + 1) * FS / n
    P = 0.0
    for c in range(x.shape[1]):
        fr = np.lib.stride_tricks.sliding_window_view(x[:, c], n)[::n // 4] * np.hanning(n)
        P = P + (np.abs(np.fft.rfft(fr)) ** 2).mean(0)
    fc = 50.0 * 2 ** (np.arange(25) / 3)
    return fc, np.array([P[(f >= c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))].sum() for c in fc]) + 1e-20
