"""Tests for compare_live.py (offline compare of a Live recording with the prediction) and smooth_predict.py.

What: a small test clip (1.2 s: 0.2 s silence, 0.8 s pink noise with two +12 dB resonances at 946 / 3000 Hz, 0.2 s silence)
      is predicted ONCE per module with the real gen~ runner; the "recordings" are built here from that
      prediction with known errors (shifted by a known offset, a known gain, a removed cut, 24-bit rounding) and the
      tool must report exactly those errors. The prediction itself is checked against two independent references: the
      input (nothing is cut at Smooth 0) and the numpy study model (test/sim/smooth_bincurve.py).
Why:  the Live test is only worth something when the compare tool is known to measure what it claims to measure.
Expected values (derived, not copied from the tool):
  - gain error -1 dB: recorded = g * predicted, g = 10^(-1/20) -> residual / predicted RMS = |1 - g| = 0.10873 -> -19.27 dB.
  - delta recorded 0.9 x predicted -> |1 - 0.9| = 0.1 -> -20.00 dB.
  - 24-bit rounding: uniform error with LSB = 2^-23 (full scale = 1.0), RMS = LSB / sqrt(12) = 3.44e-8 = -149.3 dBFS, but
    only while the signal runs (digital silence rounds to exactly 0): power x signal_s / clip_s. Relative to the predicted
    RMS r over the clip: -149.3 + 10 log10(0.8 / 1.2) - 20 log10(r) = about -130 dB here (-131.7 dB for the real 5 s WAVs
    at -18.6 dBFS RMS: bound used in the report: below -125 dB); the test computes it from the measured r, allows 0.5 dB.
  - a removed cut at one target: the measured cut depth there falls from the predicted depth to about 0 dB (< 0.7 dB).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import lfilter, sosfiltfilt, butter

import compare_live as cl
import smooth_predict as sp
import smooth_bincurve as bc
from smooth_dsp import peaking_coeffs
from smooth_signals import resonance_pink

FS = 48000
PAD, SIG = 0.2, 0.8
LEAD, TAIL = 0.2, 0.2
FREQS = (946.0, 3000.0)
OFF = int(0.37 * FS) + 1234                      # clip start inside the "recording" (samples); a known, odd value
NPERSEG = 8192


@pytest.fixture(scope="module")
def case(tmp_path_factory):
    """Clip WAV (24-bit, L == R) + sidecar in a temp folder, the clip as read back from the WAV, the prediction (runner once)."""
    d = tmp_path_factory.mktemp("live")
    n = int(SIG * FS)
    _, y = resonance_pink(n, FREQS[0], 12.0, 0.3, 5)
    y = y[:, 0]
    b, a = peaking_coeffs(FREQS[1], 12.0, 0.3, FS)
    y = lfilter(b, a, y)
    y = y / np.max(np.abs(y)) * 0.5
    pad = np.zeros(int(PAD * FS))
    mono = np.concatenate([pad, y, pad])
    sf.write(d / "mini.wav", np.stack([mono, mono], 1), FS, subtype="PCM_24")
    (d / "mini.json").write_text(json.dumps({"fs": FS, "padding_s": PAD, "signal_s": SIG, "frequencies_hz": list(FREQS)}))
    clip = sf.read(d / "mini.wav")[0][:, 0]
    pred = sp.predict(clip, FS, LEAD, TAIL, cache_dir=d / "cache")
    return dict(dir=d, clip=clip, pred=pred, layout=cl.Layout(PAD, SIG, FS))


def make_rec(pred_arr, lead, off, total, channels=2):
    """A fake recording: the prediction (which starts `lead` samples before the clip) laid so that the clip starts at sample `off`."""
    rec = np.zeros((total, channels))
    a = off - lead
    m = min(len(pred_arr), total - a)                                      # the recording may end before the prediction's tail does
    rec[a:a + m] = pred_arr[:m, None]
    return rec


def analyse(case, wet=None, delta=None, dry=None):
    return cl.analyse(case["clip"], case["layout"], FREQS, "resonance", wet=wet, delta=delta, dry=dry,
                      lead_s=LEAD, tail_s=TAIL, cache_dir=case["dir"] / "cache", nperseg=NPERSEG)


# ----------------------------------------------------------------------------------------------- prediction model

def resonance_on_noise(n):
    """A 1 kHz sine (amplitude 0.25) on faint noise."""
    noise = 0.02 * np.random.default_rng(5).standard_normal(n)
    return noise + 0.25 * np.sin(2 * np.pi * 1000.0 * np.arange(n) / FS)


def nyquist_part(x, n_fft=2048, hop=512):
    """What the STFT round trip of x (periodic Hann in and out, sum of squares 1.5) carries in the Nyquist bin."""
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n_fft) / n_fft)
    alt = (-1.0) ** np.arange(n_fft)
    xp = np.concatenate([np.zeros(n_fft - hop), x, np.zeros(n_fft)])
    acc = np.zeros_like(xp)
    for a in range(0, len(xp) - n_fft + 1, hop):
        acc[a:a + n_fft] += np.sum(xp[a:a + n_fft] * w * alt) / n_fft * alt * w
    return acc[n_fft - hop:n_fft - hop + len(x)] / 1.5


def test_with_smooth_zero_the_prediction_is_the_input_latency_compensated():
    """Nothing is cut (the sidechain is silent): wet is the input with no shift, less its Nyquist bin (which the engine
    outputs as zero), and delta is silent."""
    x = resonance_on_noise(6000)
    wet, delta = sp.process(x, FS, smoothAmt=0)
    assert wet.shape == delta.shape == x.shape
    nyq = nyquist_part(x)
    assert np.abs(nyq).max() > 1e-6
    assert np.abs(wet - (x - nyq)).max() < 1e-12 and np.abs(delta).max() < 1e-12


def test_prediction_matches_the_numpy_study_model():
    """Nodes off (the model has none), its threshold 1 dB lower as in the engine, one frame lag. Cuts agree to 0.02 dB in
    Range (test_fft_engine), an output error of 10^(0.02 / 20) - 1 = -53 dB; bins above Range High carry only noise."""
    x = resonance_on_noise(12288)
    wet, delta = sp.process(x, FS, smoothAmt=1, n1On=0, n6On=0)
    y = bc.run(np.stack([x, x], 1), offset_db=1.0, lag=1)["y"][bc.LAT:, 0]        # the model output is delayed
    m = len(y)
    err = lambda a, b: 10 * np.log10(np.sum((a - b) ** 2) / np.sum(b ** 2))
    assert err(wet[:m], y) < -40.0
    assert err(delta[:m], x[:m] - y) < -30.0
    assert err(x[:m], y) > -15.0                                                   # the cut is far above the tolerances


def test_prediction_is_cached_by_signal_and_sources(case, tmp_path):
    """Same clip -> same key and the second call comes from the cache (identical arrays); another clip -> another key."""
    p = case["pred"]
    again = sp.predict(case["clip"], FS, LEAD, TAIL, cache_dir=case["dir"] / "cache")
    assert again["cached"] and again["key"] == p["key"]
    assert np.array_equal(again["wet"], p["wet"]) and np.array_equal(again["delta"], p["delta"])
    other = sp.cache_key(case["clip"] * 0.5, FS, int(LEAD * FS), int(TAIL * FS))
    assert other != p["key"]
    assert len(p["wet"]) == len(p["dry"]) and p["start"] == int(LEAD * FS)


def test_the_prediction_cuts_the_resonances(case):
    """Sanity for the fixture: the device cuts both resonances in the model (the later tests rely on a real cut)."""
    p = case["pred"]
    a, b = case["layout"].active(p["start"])
    for f0 in FREQS:
        assert cl.cut_depth_db(p["dry"][a:b], p["wet"][a:b], f0, FS, NPERSEG) > 1.0


# ----------------------------------------------------------------------------------------------- alignment

@pytest.mark.parametrize("off", [OFF, int(0.2 * FS), int(0.9 * FS) + 7])
def test_alignment_recovers_the_offset_to_the_sample_and_the_residual_vanishes(case, off):
    p = case["pred"]
    rec = make_rec(p["wet"], p["start"], off, off + len(case["clip"]) + int(0.6 * FS))
    r = analyse(case, wet=rec)["wet"]
    assert r["offset"] == off
    assert r["peak_ratio"] > 5.0
    assert r["residual_db"]["L"] < -100.0 and r["residual_db"]["R"] < -100.0
    assert abs(r["gain_db"]) < 1e-6


def test_alignment_with_the_recording_starting_inside_the_leading_silence_and_an_inverted_polarity_flag(case):
    p = case["pred"]
    off = int(0.25 * FS) + 3
    rec = -make_rec(p["wet"], p["start"], off, off + len(case["clip"]) + 1000)
    r = analyse(case, wet=rec)["wet"]
    assert r["offset"] == off and r["polarity"] == -1
    assert abs(r["gain_db"]) < 1e-6                                          # |gain| 1, the sign is the polarity flag
    assert abs(r["residual_db"]["L"] - 20 * np.log10(2.0)) < 0.05            # inverted: |-1 - 1| = 2 -> +6.02 dB, not a null


# ----------------------------------------------------------------------------------------------- residual metrics

def test_one_db_gain_error_gives_minus_19_27_db_residual_and_a_gain_of_minus_one_db(case):
    p = case["pred"]
    g = 10 ** (-1 / 20)
    rec = make_rec(p["wet"] * g, p["start"], OFF, OFF + len(case["clip"]) + 5000)
    r = analyse(case, wet=rec)["wet"]
    assert r["offset"] == OFF
    expect = 20 * np.log10(1 - g)
    assert abs(expect - (-19.27)) < 0.01
    assert abs(r["residual_db"]["L"] - expect) < 0.05
    assert abs(r["gain_db"] - (-1.0)) < 0.01


def test_a_silent_right_channel_is_reported_per_channel(case):
    p = case["pred"]
    rec = make_rec(p["wet"], p["start"], OFF, OFF + len(case["clip"]) + 5000)
    rec[:, 1] = 0.0
    r = analyse(case, wet=rec)["wet"]
    assert r["residual_db"]["L"] < -100.0
    assert abs(r["residual_db"]["R"] - 0.0) < 0.01                           # all of the prediction is missing: 100 % error = 0 dB


def test_24_bit_rounding_gives_the_quantisation_floor(case):
    p = case["pred"]
    q = np.round(p["wet"] * 2 ** 23) / 2 ** 23
    rec = make_rec(q, p["start"], OFF, OFF + len(case["clip"]) + 5000)
    r = analyse(case, wet=rec)["wet"]
    lo, hi = case["layout"].span(p["start"], len(case["clip"]))
    rms = np.sqrt(np.mean(p["wet"][lo:hi] ** 2))
    expect = 20 * np.log10(2.0 ** -23 / np.sqrt(12.0) / rms) + 10 * np.log10(SIG / (2 * PAD + SIG))
    assert -140.0 < expect < -125.0
    assert abs(r["residual_db"]["L"] - expect) < 0.5
    assert r["offset"] == OFF


def test_delta_recording_is_compared_with_the_predicted_delta(case):
    p = case["pred"]
    exact = make_rec(p["delta"], p["start"], OFF + 11, OFF + len(case["clip"]) + 5000)
    res = analyse(case, delta=exact)["delta"]
    assert res["offset"] == OFF + 11 and res["residual_db"]["L"] < -100.0
    assert res["peak_ratio"] > 5.0                                           # aligned on the predicted delta, not on the dry clip
    off = analyse(case, delta=0.9 * exact)["delta"]
    assert abs(off["residual_db"]["L"] - (-20.0)) < 0.05                    # |1 - 0.9| = 0.1
    swapped = analyse(case, delta=make_rec(p["wet"], p["start"], OFF, OFF + len(case["clip"]) + 5000))["delta"]
    assert swapped["residual_db"]["L"] > -6.0                                # wet is not delta


def test_dry_pass_is_checked_against_the_input_per_channel(case):
    p = case["pred"]
    dry = make_rec(p["dry"], p["start"], OFF + 5, OFF + len(case["clip"]) + 5000)
    res = analyse(case, dry=dry)["dry"]
    assert res["offset"] == OFF + 5 and res["residual_db"]["L"] < -100.0 and res["residual_db"]["R"] < -100.0
    dry[:, 0] *= 10 ** (0.5 / 20)                                            # a left channel 0.5 dB too loud: 0.0593 -> -24.5 dB
    bad = analyse(case, dry=dry)["dry"]
    assert abs(bad["residual_db"]["L"] - 20 * np.log10(10 ** (0.5 / 20) - 1)) < 0.05
    assert bad["residual_db"]["R"] < -100.0


# ----------------------------------------------------------------------------------------------- per target cut depth

def test_cut_depth_measured_equals_predicted_for_an_exact_recording(case):
    p = case["pred"]
    rec = make_rec(p["wet"], p["start"], OFF, OFF + len(case["clip"]) + 5000)
    for row in analyse(case, wet=rec)["wet"]["targets"]:
        assert row["pred_cut_db"] > 1.0
        assert abs(row["cut_db"] - row["pred_cut_db"]) < 0.01


def test_a_cut_removed_at_one_target_drops_only_that_cut_depth(case):
    """rec = prediction + band-passed (dry - prediction) around 946 Hz: the cut at 946 Hz is given back, the one at 3 kHz stays."""
    p = case["pred"]
    sos = butter(4, [946.0 * 2 ** (-1 / 3), 946.0 * 2 ** (1 / 3)], btype="band", fs=FS, output="sos")
    removed = p["wet"] + sosfiltfilt(sos, p["dry"] - p["wet"])
    rec = make_rec(removed, p["start"], OFF, OFF + len(case["clip"]) + 5000)
    rows = {r["freq"]: r for r in analyse(case, wet=rec)["wet"]["targets"]}
    r946, r3k = rows[946.0], rows[3000.0]
    assert r946["pred_cut_db"] > 1.0 and r946["cut_db"] < 0.7               # given back
    assert r946["pred_cut_db"] - r946["cut_db"] > 1.0                        # by the predicted amount
    assert abs(r3k["cut_db"] - r3k["pred_cut_db"]) < 0.3                     # the other target is untouched


def test_the_dry_recording_is_the_cut_depth_reference_when_given(case):
    """A dry recording 3 dB too low would show a cut of 3 dB less at every target than the input reference."""
    p = case["pred"]
    n = OFF + len(case["clip"]) + 5000
    wet = make_rec(p["wet"], p["start"], OFF, n)
    dry = make_rec(p["dry"] * 10 ** (-3 / 20), p["start"], OFF + 40, n + 40)
    with_in = {r["freq"]: r["cut_db"] for r in analyse(case, wet=wet)["wet"]["targets"]}
    with_dry = {r["freq"]: r["cut_db"] for r in analyse(case, wet=wet, dry=dry)["wet"]["targets"]}
    for f in FREQS:
        assert abs(with_dry[f] - (with_in[f] - 3.0)) < 0.05


# ----------------------------------------------------------------------------------------------- command line

def test_cli_writes_json_and_exits_zero_even_when_the_recording_is_garbage(case, capsys):
    d = case["dir"]
    p = case["pred"]
    n = OFF + len(case["clip"]) + 5000
    sf.write(d / "rec_wet.wav", make_rec(p["wet"], p["start"], OFF, n), FS, subtype="FLOAT")
    sf.write(d / "rec_delta.wav", make_rec(p["delta"], p["start"], OFF, n), FS, subtype="FLOAT")
    noise = np.random.default_rng(0).standard_normal((n, 2)) * 0.1
    sf.write(d / "rec_bad.wav", noise, FS, subtype="FLOAT")
    common = ["--signal", str(d / "mini.wav"), "--outdir", str(d), "--cache", str(d / "cache"),
              "--lead", str(LEAD), "--tail", str(TAIL), "--nperseg", str(NPERSEG)]
    assert cl.main(common + ["--wet", str(d / "rec_wet.wav"), "--delta", str(d / "rec_delta.wav")]) == 0
    out = capsys.readouterr().out
    assert "residual" in out and "946" in out
    res = json.loads((d / "compare_mini.json").read_text())
    assert res["wet"]["offset"] == OFF and res["wet"]["residual_db"]["L"] < -100.0
    assert res["delta"]["offset"] == OFF and res["delta"]["residual_db"]["R"] < -100.0
    assert cl.main(common + ["--wet", str(d / "rec_bad.wav")]) == 0
    bad = json.loads((d / "compare_mini.json").read_text())
    assert bad["wet"]["peak_ratio"] < 3.0 and bad["wet"]["residual_db"]["L"] > -3.0   # noise: no alignment, no null; still exit 0
