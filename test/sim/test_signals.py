"""Tests for the synthetic test signals and the measurement helpers."""
import numpy as np
import pytest
from scipy import signal

from smothe_dsp import Cfg, band_centres
from smothe_signals import pink_noise, resonance_pink, saw_pad, sweep_noise, vocal, kick_bass, tone_scene
from smothe_metrics import band_levels_db, preecho_ms, null_residual_db, spectrum_peak_hz

CFG = Cfg()
FS = 48000.0
FC = band_centres(CFG)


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


def test_saw_pad_is_a_decorrelated_harmonic_stereo_signal():
    x = saw_pad(4.0)
    assert x.shape == (4 * 48000, 2) and np.max(np.abs(x)) <= 0.9 + 1e-9
    assert abs(np.corrcoef(x[:, 0], x[:, 1])[0, 1]) < 0.98
    assert spectrum_peak_hz(x[:, 0], 100.0, 130.0) == pytest.approx(110.0, abs=3.0)   # chord root A2 present


def test_sweep_noise_passes_the_geometric_mean_frequency_at_half_time():
    x = sweep_noise(6.0, f0=50.0, f1=10000.0)
    mid = x[int(2.97 * FS):int(3.03 * FS), 0]
    assert spectrum_peak_hz(mid, 200.0, 4000.0) == pytest.approx(np.sqrt(50 * 10000.0), rel=0.06)


def test_vocal_has_first_formant_hump_near_700_hz():
    x = vocal(3.0)
    fr, p = signal.welch(x[:, 0], FS, nperseg=8192)
    def band(lo, hi):
        return 10 * np.log10(p[(fr > lo) & (fr < hi)].sum())
    assert band(600, 800) > band(900, 1100) + 6.0
    assert band(1100, 1350) > band(1700, 2200) + 6.0                 # F2 hump over the valley above it


def test_kick_bass_kick_is_on_the_beat_and_silent_before_the_next():
    bass, kick = kick_bass(4.0, bpm=120.0)
    beat = int(0.5 * FS)
    assert bass.shape == kick.shape == (4 * 48000, 2)
    peak = np.max(np.abs(kick))
    for b in range(4):
        pre = kick[b * beat - 240:b * beat, 0] if b else kick[:0, 0]
        if b:
            assert np.max(np.abs(pre)) < 1e-3 * peak                # decayed before the next hit
        assert np.max(np.abs(kick[b * beat:b * beat + 240, 0])) > 0.3 * peak
    assert spectrum_peak_hz(bass[:, 0], 40.0, 120.0) < 90.0       # bass sits low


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


# ---------------------------------------------------------------- metrics
def test_band_levels_db_reads_noise_density_and_sine_power():
    rng = np.random.default_rng(1)
    x = rng.standard_normal(48000 * 10)
    L = band_levels_db(x, CFG)
    ob = CFG.oct_per_band
    bw = FC[30] * (2 ** (ob / 2) - 2 ** (-ob / 2))
    assert L[30] == pytest.approx(10 * np.log10(bw / (FS / 2)), abs=0.7)
    s = np.sin(2 * np.pi * FC[30] * np.arange(48000 * 2) / FS)
    Ls = band_levels_db(s, CFG)
    assert Ls[30] == pytest.approx(10 * np.log10(0.5), abs=0.3)


def test_preecho_ms_finds_the_start_of_energy_before_the_onset():
    fs = 48000
    y = np.zeros(2 * fs)
    on = fs
    t = np.arange(int(0.008 * fs))
    y[on - len(t):on] = 10 ** (-40 / 20) * np.sin(2 * np.pi * 500 * t / fs)     # -40 dB burst starting 8 ms early
    y[on:on + 2000] = np.sin(2 * np.pi * 100 * np.arange(2000) / fs)
    assert preecho_ms(y, on, fs, thr_db=-50.0) == pytest.approx(8.0, abs=1.0)
    y2 = np.zeros_like(y); y2[on:on + 2000] = np.sin(2 * np.pi * 100 * np.arange(2000) / fs)
    assert preecho_ms(y2, on, fs, thr_db=-50.0) == 0.0


def test_null_residual_db_is_peak_dbfs_after_delay():
    x = np.zeros(1000); x[10] = 1.0
    y = np.zeros(1000); y[110] = 1.0; y[500] = 1e-3
    assert null_residual_db(y, x, 100) == pytest.approx(-60.0, abs=1e-6)
