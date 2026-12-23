"""Tests for render_signals.py: the WAV files played into the device for a live comparison with the prototype.

What: renders both files into a temp folder, decodes them with the stdlib wave module + numpy (not with the
      renderer's own code) and checks format, determinism, level, framing and the spectral content.
Why:  a live test is only meaningful when the played audio has exactly the resonances / tones the prototype
      predicted, at a safe level, without clicks. Expected excesses are derived from the generator parameters:
      resonance = analytic RBJ peaking response (written here from the cookbook formula), tone = tone power
      10^(12/10) over the noise in the same 1/6-oct band. Measurement = Welch PSD whitened by f (pink noise is
      1/f), 1/3-oct window at f0 vs 1/3-oct flank windows at +-2/3 oct (tones: +-1/12-oct window vs flanks
      0.2..0.4 oct away). Tolerance 1.0 dB (Welch scatter about 0.3 dB, plus the random noise realisation).
"""
import hashlib
import json
import wave

import numpy as np
import pytest
from scipy import signal

from render_signals import render_all, RESONANCE_HZ, TONES_HZ, FS, PAD_S, SIGNAL_S

TOL_DB = 1.0
TONE_TOL_DB = 3.0
PROBE_TOL_DB = 2.0                                                               # between the resonances the dip is small: noise scatter of both windows adds up (measured up to 1.4 dB)
FILES = ("resonance.wav", "tones.wav")


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    """Render once into a temp folder (no plots), return the folder."""
    out = tmp_path_factory.mktemp("live")
    render_all(out, plots=False)
    return out


def _read(path):
    """Decode a 24-bit PCM WAV with the stdlib: (params, int32 array [n, ch], raw data bytes)."""
    with wave.open(str(path), "rb") as w:
        params = w.getparams()
        raw = w.readframes(w.getnframes())
    b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
    v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
    v = np.where(v >= 1 << 23, v - (1 << 24), v)
    return params, v.reshape(-1, params.nchannels), raw


def _float(path):
    """WAV as float array in [-1, 1) [n, ch]."""
    return _read(path)[1] / 8388608.0


def _rbj_power(f, f0, gain_db, bw_oct):
    """Power response |H|^2 of an RBJ peaking bell (bandwidth form), evaluated analytically at f (Hz)."""
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / FS
    al = np.sin(w0) * np.sinh(np.log(2) / 2 * bw_oct * w0 / np.sin(w0))
    b = np.array([1 + al * A, -2 * np.cos(w0), 1 - al * A])
    a = np.array([1 + al / A, -2 * np.cos(w0), 1 - al / A])
    z = np.exp(-1j * 2 * np.pi * np.asarray(f) / FS)
    num = b[0] + b[1] * z + b[2] * z ** 2
    den = a[0] + a[1] * z + a[2] * z ** 2
    return np.abs(num / den) ** 2


def _whitened_psd(x):
    """Welch PSD of the steady part (0.1 s inside the fades) times f / 1 kHz, so pink noise reads flat."""
    seg = x[int((PAD_S + 0.1) * FS):int((PAD_S + SIGNAL_S - 0.1) * FS)]
    f, p = signal.welch(seg, FS, nperseg=16384)
    return f, p * f / 1000.0


def _res_excess(x, f0):
    """Measured excess (dB): mean whitened PSD in the 1/3-oct window at f0 over the mean in the flank windows at +-2/3 oct."""
    f, p = _whitened_psd(x)
    win = lambda c: (f > c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))
    flank = np.mean(np.concatenate([p[win(f0 * 2 ** (2 / 3))], p[win(f0 * 2 ** (-2 / 3))]]))
    return 10 * np.log10(np.mean(p[win(f0)]) / flank)


def _res_expected(bells, probe):
    """Expected excess (dB) at `probe`: analytic cascade of all bells averaged over the same windows (flat whitened noise)."""
    g = np.linspace(-1 / 6, 1 / 6, 401)
    def mean_power(c):
        fr = c * 2 ** g
        return np.mean(np.prod([_rbj_power(fr, fb, 12.0, 0.3) for fb in bells], axis=0))
    flank = 0.5 * (mean_power(probe * 2 ** (2 / 3)) + mean_power(probe * 2 ** (-2 / 3)))
    return 10 * np.log10(mean_power(probe) / flank)


def _tone_excess(x, f0):
    """Measured tone excess (dB): power in +-1/12 oct around f0 over the whitened noise level (flanks 0.2..0.4 oct away) in that bandwidth."""
    f, p = _whitened_psd(x)
    df = f[1] - f[0]
    lo, hi = f0 * 2 ** (-1 / 12), f0 * 2 ** (1 / 12)
    inband = (f > lo) & (f < hi)
    d = np.abs(np.log2(np.maximum(f, 1e-3) / f0))
    flank = np.mean(p[(d > 0.2) & (d < 0.4)])
    return 10 * np.log10(np.sum(p[inband]) * df / (flank * (hi - lo)))


def test_wav_header_is_48k_24bit_stereo_with_framing_length(rendered):
    for name in FILES:
        params, pcm, _ = _read(rendered / name)
        assert (params.framerate, params.sampwidth, params.nchannels) == (48000, 3, 2)
        assert params.nframes == int(round((SIGNAL_S + 2 * PAD_S) * 48000)) == 240000


def test_render_is_deterministic_and_sidecar_hash_matches_the_samples(rendered, tmp_path):
    render_all(tmp_path, plots=False)
    for name in FILES:
        a = (rendered / name).read_bytes()
        b = (tmp_path / name).read_bytes()
        assert hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest()
        meta = json.loads((rendered / name.replace(".wav", ".json")).read_text())
        raw = _read(rendered / name)[2]
        assert meta["sha256"] == hashlib.sha256(raw).hexdigest()


def test_peak_is_about_minus_6_dbfs_without_clipping(rendered):
    for name in FILES:
        x = _float(rendered / name)
        peak = 20 * np.log10(np.max(np.abs(x)))
        assert -7.0 <= peak <= -5.5
        assert np.max(np.abs(_read(rendered / name)[1])) < 8388607


def test_left_equals_right_exactly(rendered):
    for name in FILES:
        pcm = _read(rendered / name)[1]
        assert np.array_equal(pcm[:, 0], pcm[:, 1])
        assert np.count_nonzero(pcm[:, 0]) > 0.9 * int(SIGNAL_S * FS)          # not an all-zero pair


def test_silence_padding_is_exactly_zero_and_the_signal_starts_right_after(rendered):
    n = int(PAD_S * FS)
    for name in FILES:
        pcm = _read(rendered / name)[1]
        assert np.all(pcm[:n] == 0) and np.all(pcm[-n:] == 0)
        assert np.count_nonzero(pcm[n:n + int(0.05 * FS), 0]) > 0.9 * int(0.05 * FS)


def test_noise_edges_fade_in_and_out_over_10_ms(rendered):
    n = int(PAD_S * FS)
    for name in FILES:
        x = _float(rendered / name)[:, 0]
        mid = np.sqrt(np.mean(x[n + int(1.0 * FS):n + int(2.0 * FS)] ** 2))
        head = np.sqrt(np.mean(x[n:n + int(0.002 * FS)] ** 2))                  # first 2 ms of a 10 ms raised-cosine ramp: ~0.04 of the level
        tail = np.sqrt(np.mean(x[n + int(SIGNAL_S * FS) - int(0.002 * FS):n + int(SIGNAL_S * FS)] ** 2))
        assert head < 0.15 * mid and tail < 0.15 * mid
        full = np.sqrt(np.mean(x[n + int(0.012 * FS):n + int(0.05 * FS)] ** 2))
        assert full > 0.5 * mid                                                   # the ramp is over after 10 ms (full level, not a long fade)


def test_each_resonance_is_visible_with_the_analytic_excess(rendered):
    x = _float(rendered / "resonance.wav")[:, 0]
    assert list(RESONANCE_HZ) == [212.0, 946.0, 4227.0]
    for f0 in RESONANCE_HZ:
        expected = _res_expected(RESONANCE_HZ, f0)
        assert expected > 6.0                                                     # the expectation itself is a real bump
        assert _res_excess(x, f0) == pytest.approx(expected, abs=TOL_DB)


def test_resonance_file_is_flat_pink_away_from_the_resonances(rendered):
    x = _float(rendered / "resonance.wav")[:, 0]
    for probe in (500.0, 1900.0, 9000.0):
        expected = _res_expected(RESONANCE_HZ, probe)                            # small: bell tails reach the flank windows by a few dB at most
        assert abs(expected) < 3.0
        assert _res_excess(x, probe) == pytest.approx(expected, abs=PROBE_TOL_DB)


def test_each_tone_sits_12_db_over_the_noise_in_its_sixth_octave(rendered):
    x = _float(rendered / "tones.wav")[:, 0]
    assert len(TONES_HZ) == 6
    expected = 10 * np.log10(1 + 10 ** (12 / 10))                                # tone power = 12 dB over the noise power in the same band
    ex = [_tone_excess(x, f0) for f0 in TONES_HZ]
    for e in ex:
        assert e == pytest.approx(expected, abs=TONE_TOL_DB)
    assert np.mean(ex) == pytest.approx(expected, abs=TOL_DB)


def test_tone_free_regions_show_no_tone_excess(rendered):
    x = _float(rendered / "tones.wav")[:, 0]
    for f0 in (5000.0, 9000.0):                                                  # far above the highest tone: only noise, excess 0 by definition
        assert abs(_tone_excess(x, f0)) < 1.0


def test_sidecar_lists_the_frequencies_seed_and_generators(rendered):
    meta = json.loads((rendered / "resonance.json").read_text())
    assert meta["frequencies_hz"] == list(RESONANCE_HZ) and meta["gain_db"] == 12.0 and meta["bw_oct"] == 0.3
    assert meta["fs"] == 48000 and meta["bits"] == 24 and meta["channels"] == 2 and "seed" in meta
    assert "resonance_pink" in meta["generators"]
    meta = json.loads((rendered / "tones.json").read_text())
    assert meta["frequencies_hz"] == [float(t) for t in TONES_HZ]
    assert "_tone_scene" in meta["generators"]
