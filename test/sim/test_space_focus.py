"""Tests of the Space Focus explainer generator (smothe_space_focus): synthetic signals, expectations derived by hand."""
import numpy as np

import smothe_real as sr
import smothe_space_focus as sf

FS = 48000
DF = FS / 2048


def tones(n, parts):
    """Stereo sum of sines on exact FFT bins: parts = [(bin, dB re full scale)]."""
    t = np.arange(n) / FS
    x = sum(10 ** (db / 20) * np.sin(2 * np.pi * k * DF * t + k) for k, db in parts)
    return np.stack([x, x], 1)


def test_focus_maps_to_zero_and_full_distances():
    assert sf.thresholds(1.0) == (18.0, 12.0)                        # (zero, full)
    assert sf.thresholds(0.0) == (48.0, 24.0)
    assert np.allclose(sf.thresholds(0.5), (33.0, 18.0))


def test_ducked_ranges_reports_runs_of_bins_above_the_minimum_cut():
    cut = np.zeros(1025)
    cut[10:13] = 8.0
    cut[20] = 5.9
    cut[40:42] = 6.0
    got = sf.ducked_ranges(cut)
    assert np.allclose(got, [(10 * DF, 12 * DF), (40 * DF, 41 * DF)])


def has(ranges, f):
    return any(lo <= f <= hi for lo, hi in ranges)


def test_low_focus_ducks_the_weaker_partials_too():
    # partials 0, 16, 21 and 40 dB under the line that falls 3 dB per octave from the loudest one
    sc = tones(FS, [(k, -6 - d - 3 * np.log2(k / 10)) for k, d in ((10, 0), (43, 16), (128, 21), (256, 40))])
    main = np.random.default_rng(1).normal(0, 0.1, (FS, 2))          # pad content everywhere
    hi = sf.ducked_ranges(sf.duck_cut(sc, main, 1.0)[60])
    lo = sf.ducked_ranges(sf.duck_cut(sc, main, 0.0)[60])
    assert [has(hi, k * DF) for k in (10, 43, 128, 256)] == [True, False, False, False]
    assert [has(lo, k * DF) for k in (10, 43, 128, 256)] == [True, True, True, False]
    assert abs(sf.duck_cut(sc, main, 1.0)[60, 10] - 12.0) < 0.1      # full Max Cut at the loudest frequency


def test_peak_hz_interpolates_between_bins():
    t = np.arange(FS) / FS
    x = 0.5 * np.sin(2 * np.pi * 440.0 * t)
    assert abs(sf.peak_hz(np.stack([x, x], 1), 50) - 440.0) < 4.0


def test_matched_versions_have_equal_loudness():
    rng = np.random.default_rng(2)
    a = rng.normal(0, 0.05, (4 * FS, 2))
    out = sf.matched({'dry': a, 'f100': 0.5 * a, 'f0': 0.2 * a + 0.01 * rng.normal(0, 1, a.shape)})
    got = [sr.loudness(out[k]) for k in ('dry', 'f100', 'f0')]
    assert max(got) - min(got) < 0.05
    assert abs(got[0] - sr.loudness(a)) < 0.05                       # referenced to the dry version


def test_melody_notes_are_strong_pad_partials_between_c4_and_c5():
    pad = tones(17 * FS, [(6, -3), (13, -10), (17, -12), (20, -14), (40, -5)])   # 141, 305, 398, 469, 938 Hz
    notes = sf.melody_notes(pad, count=3)
    assert np.allclose(sorted(notes), [13 * DF, 17 * DF, 20 * DF], atol=3.0)


def test_the_cut_is_built_without_any_widening():
    sc = tones(FS, [(43, -6)])
    main = np.random.default_rng(1).normal(0, 0.1, (FS, 2))
    ((lo, hi),) = sf.ducked_ranges(sf.duck_cut(sc, main, 1.0)[60])
    assert np.allclose([lo, hi], [41 * DF, 45 * DF])                 # the analysis main lobe around bin 43, no more


def test_sidechain_picture_is_the_spectrum_of_the_bins():
    L = np.full(1025, -90.0)
    L[14], L[40] = -10.0, -20.0
    got = sf.sidechain_curve(L)
    at = lambda f: got[np.argmin(np.abs(sf.MID - f))]
    assert abs(at(14 * DF) - (-10.0)) < 1.0 and abs(at(40 * DF) - (-20.0)) < 1.0
    assert at(16 * DF) == -90.0 and at(12 * DF) == -90.0             # two bins away: nothing of the partial
    assert got.max() == -10.0


def test_encode_writes_aac_audio_in_an_mp4_container(tmp_path):
    (tmp_path / 'wav').mkdir()
    sf.encode('a', tones(FS, [(43, -6)]), tmp_path)
    data = (tmp_path / 'a.mp4').read_bytes()
    assert data[4:8] == b'ftyp' and b'mp4a' in data and not (tmp_path / 'a.m4a').exists()


def test_level_label_goes_to_the_side_the_curve_reaches_less():
    col = np.full(len(sf.MID), -90.0)
    col[sf.MID > 2000] = -10.0                                       # loud on the right only
    assert sf.label_side(col, -40.0) == 'left'
    assert sf.label_side(col[::-1], -40.0) == 'right'
    assert sf.label_side(np.full(len(sf.MID), -90.0), -40.0) == 'right'
