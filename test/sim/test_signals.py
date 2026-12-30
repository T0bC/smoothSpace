"""Tests for the synthetic test signals and the peaking bell they are made with."""
import numpy as np
import pytest
from scipy import signal

from smooth_dsp import peaking_coeffs
from smooth_signals import pink_noise, resonance_pink, tone_scene

FS = 48000.0


def _psd_db(x, f):
    fr, p = signal.welch(x, FS, nperseg=8192)
    return 10 * np.log10(np.interp(f, fr, p))


def test_pink_noise_falls_3_db_per_octave_and_has_requested_rms():
    x = pink_noise(48000 * 8, np.random.default_rng(0), rms=0.1)
    assert np.sqrt(np.mean(x ** 2)) == pytest.approx(0.1, rel=1e-6)
    d = _psd_db(x, 200.0) - _psd_db(x, 12800.0)                 # 6 octaves
    assert d == pytest.approx(18.0, abs=1.2)


def test_resonance_pink_boosts_by_the_requested_gain_at_f0_only():
    ref, res = resonance_pink(48000 * 8, f0=1000.0, gain_db=12.0, bw_oct=0.3, seed=5)
    assert ref.shape == res.shape == (48000 * 8, 2)
    d = _psd_db(res[:, 0], 1000.0) - _psd_db(ref[:, 0], 1000.0)
    assert d == pytest.approx(12.0, abs=1.0)
    far = _psd_db(res[:, 0], 5000.0) - _psd_db(ref[:, 0], 5000.0)
    assert abs(far) < 0.7


def test_tone_scene_puts_each_tone_12_db_over_the_noise_in_its_sixth_octave():
    n, tones = 48000 * 8, [500.0, 1500.0, 4000.0]
    y = tone_scene(n, tones, np.random.default_rng(9))
    noise = tone_scene(n, [], np.random.default_rng(9))         # the noise is drawn first, so it is the same
    assert np.array_equal(y, tone_scene(n, tones, np.random.default_rng(9)))
    f = np.fft.rfftfreq(n, 1 / FS)
    P = np.abs(np.fft.rfft(y[:, 0] - noise[:, 0])) ** 2
    Pn = np.abs(np.fft.rfft(noise[:, 0])) ** 2
    for f0 in tones:
        band = (f >= f0 * 2 ** (-1 / 12)) & (f < f0 * 2 ** (1 / 12))
        assert 10 * np.log10(P[band].sum() / Pn[band].sum()) == pytest.approx(12.0, abs=1.0)


# ---------------------------------------------------------------- smooth_dsp
def test_peaking_coeffs_hit_gain_at_centre_and_zero_db_is_identity():
    fs = 48000.0
    for f0, g, bw in [(100.0, -9.0, 0.17), (1000.0, 6.0, 0.5), (15000.0, -12.0, 0.17)]:
        b, a = peaking_coeffs(f0, g, bw, fs)
        _, h = signal.freqz(b, a, worN=[f0], fs=fs)
        assert 20 * np.log10(abs(h[0])) == pytest.approx(g, abs=1e-6)
        _, h = signal.freqz(b, a, worN=[f0 * 8 if f0 < 2000 else f0 / 8], fs=fs)
        assert abs(20 * np.log10(abs(h[0]))) < 0.5
    b, a = peaking_coeffs(1000.0, 0.0, 0.17, fs)
    assert np.array_equal(b, a)


def test_peaking_coeffs_bandwidth_is_octave_width_at_half_gain():
    fs = 96000.0
    b, a = peaking_coeffs(1000.0, 12.0, 1.0, fs)                            # RBJ BW in octaves: half-gain points 1 oct apart
    f = np.geomspace(500, 2000, 4001)
    _, h = signal.freqz(b, a, worN=f, fs=fs)
    db = 20 * np.log10(abs(h))
    half = f[db >= 6.0]
    assert np.log2(half[-1] / half[0]) == pytest.approx(1.0, abs=0.03)
