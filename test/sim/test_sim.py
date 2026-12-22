"""Tests for the pipeline glue in smothe_sim: process(), notch control, accuracy / pre-echo measurements, op counts, case export."""
import json

import numpy as np
import pytest

from smothe_dsp import Cfg, Params, Node, band_centres, band_index, control_run, knee, bin_map
from smothe_signals import resonance_pink, kick_bass
from smothe_sim import process, aligned, cut_accuracy, static_preecho, op_counts, build_cases

CFG = Cfg()
FS = CFG.fs


def test_process_smooth_zero_is_exact_in_zero_mode_and_delayed_identity_in_precise():
    x = np.random.default_rng(0).standard_normal((9600, 2)) * 0.2
    prm = Params(smooth=0.0, space=0.0)
    yz = process(x, None, CFG, prm, 'zero')['y']
    assert np.array_equal(yz, x)
    yp = process(x, None, CFG, prm, 'precise')['y']
    assert np.max(np.abs(yp[1984:] - x[:-1984])) < 1e-12 and np.max(np.abs(yp[:1984])) == 0.0


def test_aligned_removes_the_precise_delay_only():
    x = np.arange(5000.0)[:, None] * np.ones((1, 2))
    ya, xa = aligned(np.roll(x, 1984, axis=0), x, 'precise')
    assert np.array_equal(ya, xa) and len(ya) == 5000 - 1984
    ya, xa = aligned(x, x, 'zero')
    assert len(ya) == 5000


def test_notch_control_moves_a_narrow_tone_cut_into_a_notch_and_leaves_a_broad_bump_to_the_bands():
    T = 800
    tone = np.full((T, 60), -40.0); tone[:, 30] += 12.0
    prm = Params(smooth=1.0, focus=0.0, nodes=[], notches=True)
    out = control_run(tone, np.full_like(tone, -120.0), CFG, prm)
    fc30 = float(band_centres(CFG)[30])
    band_hz = fc30 * (2 ** (CFG.oct_per_band / 2) - 2 ** (-CFG.oct_per_band / 2))
    wf = max(fc30 * (2 ** CFG.notch_half_oct - 1), CFG.notch_min_bins * FS / CFG.N)
    full = min(12.0, float(knee(12.0 + 10 * np.log10(band_hz / wf), CFG.thr_db)))   # a tone fills one notch width, not the whole band
    idx, depth = out['notches']
    assert depth[-1].max() == pytest.approx(full, abs=1e-3)
    assert full > float(knee(12.0, CFG.thr_db)) + 1.0                          # deeper than the band-level overshoot
    assert idx[-1][np.argmax(depth[-1])] == pytest.approx(30.0, abs=0.01)
    assert out['r'][-1, 30] == pytest.approx(0.0, abs=1e-3)                    # the band no longer double-cuts the tone
    bump = np.full((T, 60), -40.0); bump[:, 27:34] += 12.0
    ob = control_run(bump, np.full_like(bump, -120.0), CFG, prm)
    assert ob['notches'][1].max() == 0.0
    assert ob['r'][-1].max() > 3.0


def _band_excess_analytic(f0, gain_db, bw_oct):
    """Pink-weighted mean power gain of the resonance bell over the 1/6-octave band at f0, in dB (closed-form integral by freqz)."""
    from scipy import signal
    from smothe_dsp import peaking_coeffs
    h = 2 ** (CFG.oct_per_band / 2)
    f = np.geomspace(f0 / h, f0 * h, 2001)
    b, a = peaking_coeffs(f0, gain_db, bw_oct, FS)
    g = np.abs(signal.freqz(b, a, worN=f, fs=FS)[1]) ** 2
    return 10 * np.log10(np.trapezoid(g / f, f) / np.trapezoid(1 / f, f))


def _pink_res(mode, f0=float(band_centres(CFG)[33]), dur=3.0, smooth=1.0, focus=0.0):
    prm = Params(smooth=smooth, focus=focus, nodes=[], attack_ms=5.0, release_ms=120.0, max_cut=24.0)
    return cut_accuracy(mode, f0, CFG, prm, dur=dur, seed=2)


@pytest.mark.parametrize('mode', ['precise', 'zero'])
def test_cut_accuracy_realised_cut_equals_commanded_cut(mode):
    m = _pink_res(mode)
    assert m['excess_before'] == pytest.approx(_band_excess_analytic(float(band_centres(CFG)[33]), 12.0, 0.3), abs=0.6)   # the synthetic resonance is there
    assert m['commanded'] > 3.0
    assert m['realised'] == pytest.approx(m['commanded'], abs=1.5)
    assert m['excess_after'] == pytest.approx(m['excess_before'] - m['realised'], abs=0.2)


def test_static_preecho_zero_latency_is_causal_precise_rings_before_the_hit():
    bass, kick = kick_bass(2.0)
    assert static_preecho('zero', kick, 12.0, 40.0, 90.0, CFG)['preecho_ms'] == 0.0
    p = static_preecho('precise', kick, 12.0, 40.0, 90.0, CFG)
    assert 0.0 < p['preecho_ms'] <= 43.0                                          # bounded by one window (2048 / 48 kHz)


def test_op_counts_follow_the_architecture():
    c = op_counts(CFG, spread=1.0, sc=True, notch_bells=0)
    assert c['analysis_biquads'] == 60 and c['sc_analysis_biquads'] == 60
    assert c['cascade_biquads_zero'] == 120                                      # 60 bells x 2 channels
    assert op_counts(CFG, 1.0, False, 4)['cascade_biquads_zero'] == 128
    assert op_counts(Cfg(detector='power'), 1.0, False, 0)['analysis_biquads'] == 120
    row = np.exp(-0.5 * (np.abs(np.arange(60) - 30) * CFG.oct_per_band / 0.5) ** 2)
    taps = int(np.sum(row > 1e-3)) - 3                                           # centre zone of 3 bands removed
    assert c['smoothing_taps'] == taps
    assert c['control_macs_per_tick'] > 60 * taps                                # smoothing alone is a lower bound
    assert c['control_per_sample'] == pytest.approx(c['control_macs_per_tick'] / 32)
    assert c['zero_deconv_macs_per_tick'] == 13 * 60                             # 13-tap deconvolution over 60 bands, once per tick


def test_build_cases_are_self_consistent_with_closed_forms_and_compact():
    c = build_cases()
    assert len(json.dumps(c)) < 200_000
    n = c['nodes'][1]
    f = np.array(n['f'])
    exp = np.ones_like(f)
    for nd in n['nodes']:
        d = np.log2(f / nd['freq'])
        if nd['kind'] == 'bell':
            exp += nd['amount'] * np.exp(-0.5 * (d / (nd['width'] / 2)) ** 2)
        else:                                                                        # high shelf
            t = np.clip(d / nd['width'] + 0.5, 0, 1)
            exp += nd['amount'] * t * t * (3 - 2 * t)
    assert np.array(n['w']) == pytest.approx(np.clip(exp, 0, 2), abs=1e-5)
    assert c['nodes'][2]['w'][int(np.argmin(np.abs(np.array(c['nodes'][2]['f']) - 250.0)))] == 2.0   # two +100 % bells clamp, Off node ignored
    bm = c['binmap']['u']
    assert bm[43] == pytest.approx(np.log(43 * 48000 / 2048 / 20) / np.log(1000) * 60 - 0.5, abs=1e-4)
    ar = c['ar'][0]
    aa = 1 - np.exp(-ar['K'] / (ar['fs'] * ar['attack_ms'] * 1e-3))
    assert ar['out'][0] == pytest.approx(ar['r'][0] * aa, abs=1e-5)
    sm = c['smoothing'][0]
    assert len(sm['S']) == 60 == len(sm['L'])
    rc = c['reductions'][0]
    assert rc['r_smooth'][rc['spike_band']] == pytest.approx(rc['smooth'] * rc['w'][rc['spike_band']] * float(knee(rc['e'][rc['spike_band']], rc['thr_db'])), abs=1e-4)


# ---------------------------------------------------------------- measurement glue
from smothe_sim import zero_vs_precise, write_wav, cut_timing


def test_write_wav_roundtrips_within_24_bit_resolution(tmp_path):
    import soundfile as sf
    x = np.random.default_rng(0).uniform(-0.8, 0.8, (4800, 2))
    write_wav(tmp_path / 'a.wav', x)
    y, fs = sf.read(tmp_path / 'a.wav')
    assert fs == 48000 and y.shape == x.shape
    assert np.max(np.abs(y - x)) < 2 ** -22


def test_zero_vs_precise_is_null_without_cut_and_finite_with_cut():
    x = np.random.default_rng(1).standard_normal((24000, 2)) * 0.1
    m0 = zero_vs_precise(x, None, CFG, Params(smooth=0.0))
    assert m0['rms_diff_db_re_input'] < -250
    ref, res = resonance_pink(48000 * 3, float(band_centres(CFG)[33]), 12.0, 0.3, 4)
    m = zero_vs_precise(res, None, CFG, Params(smooth=1.0, focus=0.0, nodes=[], max_cut=24.0))
    assert -60 < m['rms_diff_db_re_input'] < -10
    assert m['diff_re_removed_db'] < 0.0                                        # the two modes agree better than the cut itself


def test_cut_timing_reports_when_the_low_band_drops_relative_to_the_kick():
    _, kick_all = kick_bass(3.0)
    kick = np.zeros_like(kick_all); kick[24000:48000] = kick_all[24000:48000]                   # one isolated hit at 0.5 s
    bass = np.tile((0.5 * np.sin(2 * np.pi * 55.0 * np.arange(3 * 48000) / FS))[:, None], (1, 2))   # steady 55 Hz main
    prm = Params(smooth=0.0, space=1.0, nodes=[], max_cut=12.0, space_attack_ms=5.0)
    zero = cut_timing('zero', bass, kick, CFG, prm, onset=24000)
    p0 = cut_timing('precise', bass, kick, Cfg(la_ms=0.0), prm, onset=24000)
    p5 = cut_timing('precise', bass, kick, Cfg(la_ms=5.0), prm, onset=24000)
    assert abs(p0 - zero) < 3.0                                                 # no look-ahead: Precise reacts like Zero (up to window smoothing)
    assert 4.0 < zero - p5 < 12.0                                               # 5 ms look-ahead (+ window anticipation) leads Zero by about that
