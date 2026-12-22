"""Tests for the helpers behind the decision sweeps (the sweeps themselves are drivers whose tables are read, not asserted)."""
import numpy as np
import pytest

from smothe_dsp import Cfg, band_centres, band_index, band_freq
from smothe_decide import tone_excess_db, d_K

FS = 48000.0


def test_band_freq_inverts_band_index():
    f = np.array([25.0, 440.0, 8000.0])
    assert band_freq(band_index(f, Cfg()), Cfg()) == pytest.approx(f)
    assert band_freq(0, Cfg()) == pytest.approx(band_centres(Cfg())[0])


def test_tone_excess_db_reads_tone_over_the_median_of_the_surrounding_bins():
    n = 96000
    rng = np.random.default_rng(0)
    t = np.arange(n) / FS
    noise = rng.standard_normal(n) * 0.01
    x = noise + 0.1 * np.sin(2 * np.pi * 1000.0 * t)
    # tone power in one Hann-weighted bin vs noise per bin: 20 log10(A / 2 * sum(w)) vs median of Rayleigh noise bins
    w = np.hanning(n)
    tone_bin = 20 * np.log10(0.1 / 2 * w.sum())
    noise_med = 20 * np.log10(0.01 * np.sqrt(np.sum(w ** 2)) * np.sqrt(np.log(2)))      # Rayleigh median: sigma_r sqrt(2 ln 2), sigma_r^2 = var sum w^2 / 2
    assert tone_excess_db(x, np.array([1000.0])) == pytest.approx(tone_bin - noise_med, abs=1.5)


def test_d_K_error_vanishes_for_the_reference_and_grows_with_the_interval():
    rows = {r['K']: r for r in d_K()}
    assert rows[1]['rms_err_db'] == 0.0
    assert rows[8]['rms_err_db'] < rows[64]['rms_err_db'] < rows[256]['rms_err_db']
    assert rows[32]['control_ops_rel'] == 1.0 and rows[16]['control_ops_rel'] == 2.0
