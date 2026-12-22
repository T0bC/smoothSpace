"""smotheSpace DSP prototype: pipeline, measurements, decision sweeps, case export, CLI.

Usage (from test/sim):  python smothe_sim.py {decide|measure|export|all}   (see run_sim.sh)
"""
import json
import sys
from pathlib import Path

import numpy as np

from smothe_dsp import *            # noqa: F401,F403  (engine, re-exported)
from smothe_dsp import (Cfg, Params, Node, band_centres, band_index, analyse, control_run, apply_zero, apply_precise,
                        bin_map, knee, node_weights, smoothing_matrix, reference_curve, ar_filter, space_f,
                        peaking_coeffs, bell_taps, pick_notches, notch_shape_db, bell_scale, _bank_sos, env_coeffs)
from smothe_metrics import band_levels_db, preecho_ms
from smothe_signals import resonance_pink

HERE = Path(__file__).resolve().parent
OUT = HERE / 'out'


def process(x2, sc2, cfg, prm, mode):
    """Full device model: analysis -> control -> apply ('zero' | 'precise'). sc2 = sidechain stereo or None."""
    L = analyse(x2, cfg)
    Lsc = analyse(sc2, cfg) if sc2 is not None else np.full_like(L, -120.0)
    ctl = control_run(L, Lsc, cfg, prm)
    notches = ctl.get('notches')
    y = apply_zero(x2, ctl['r'], cfg, notches) if mode == 'zero' else apply_precise(x2, ctl['r'], cfg, notches)
    return dict(y=y, L=L, Lsc=Lsc, ctl=ctl, r=ctl['r'], notches=notches)


def aligned(y, x, mode, lat=1984):
    """Trim y and x so that sample n of both refers to the same input sample (Precise output is delayed by lat)."""
    return (y[lat:], x[:len(x) - lat]) if mode == 'precise' else (y, x)


def cut_accuracy(mode, f0, cfg, prm, dur=4.0, seed=0, gain_db=12.0, bw_oct=0.3):
    """+12 dB resonance on pink noise: before / after excess over the reference noise and the cut the control commanded."""
    n = int(dur * cfg.fs)
    ref, res = resonance_pink(n, f0, gain_db, bw_oct, seed)
    p = process(res, None, cfg, prm, mode)
    i = int(round(float(band_index(f0, cfg))))
    s0 = n // 3
    y, x = aligned(p['y'], res, mode)
    _, rf = aligned(p['y'], ref, mode)
    seg = slice(s0, None)
    Lr = band_levels_db(res[seg, 0] if mode == 'zero' else x[seg, 0], cfg)
    Lo = band_levels_db(y[seg, 0], cfg)
    Lf = band_levels_db(rf[seg, 0], cfg)
    commanded = float(np.mean(p['r'][s0 // cfg.K:, i]))
    return dict(band=i, excess_before=float(Lr[i] - Lf[i]), excess_after=float(Lo[i] - Lf[i]),
                realised=float(Lr[i] - Lo[i]), commanded=commanded,
                peak_after=float(np.max(Lo[max(i - 3, 0):i + 4] - Lf[max(i - 3, 0):i + 4])))


def static_preecho(mode, kick, cut_db, flo, fhi, cfg):
    """Constant cut over the bands in [flo, fhi] on one isolated kick; energy before the onset = pre-echo of the apply path."""
    beat = int(0.5 * cfg.fs)
    x = np.zeros_like(kick)
    x[beat:2 * beat] = kick[beat:2 * beat]
    T = len(x) // cfg.K
    r = np.zeros((T, cfg.B))
    fc = band_centres(cfg)
    r[:, (fc >= flo) & (fc <= fhi)] = cut_db
    y = apply_zero(x, r, cfg) if mode == 'zero' else apply_precise(x, r, cfg)
    on = beat + (cfg.lat_p if mode == 'precise' else 0)
    return dict(preecho_ms=preecho_ms(y[:, 0], on, cfg.fs, -50.0), preecho60_ms=preecho_ms(y[:, 0], on, cfg.fs, -60.0),
                onset=on, y=y)


def op_counts(cfg, spread, sc, notch_bells):
    """Per-sample / per-tick operation counts for gen~ planning (flops: 1 mul or add = 1)."""
    B, K = cfg.B, cfg.K
    banks = 2 if cfg.detector in ('lvlmax', 'power') else 1
    d = np.arange(-B, B + 1)
    sigma = max(spread, 1e-3) / 2
    taps = int(np.sum(np.exp(-0.5 * (np.abs(d) * cfg.oct_per_band / sigma) ** 2) > 1e-3)) - (2 * cfg.excl + 1)
    taps = min(taps, B - (2 * cfg.excl + 1))
    macs = 2 * B * taps + 25 * B                                    # mean + soft-top smoothing, ~25 scalar ops per band
    c = dict(analysis_biquads=B * banks, sc_analysis_biquads=B * banks if sc else 0,
             cascade_biquads_zero=2 * (B + notch_bells), smoothing_taps=taps,
             control_macs_per_tick=macs, control_per_sample=macs / K,
             transcendental_per_tick=3 * B, zero_coeff_ops_per_tick=15 * (B + notch_bells), zero_deconv_macs_per_tick=len(bell_taps(cfg)) * B)
    bp, env = 8, 4                                                   # band-pass biquad flops, square + one-pole flops
    c['flops_analysis_per_sample'] = (c['analysis_biquads'] + c['sc_analysis_biquads']) * (bp + env)
    c['flops_cascade_per_sample'] = c['cascade_biquads_zero'] * 9
    c['flops_fft_per_sample_est'] = 2 * 2 * 2.5 * cfg.N * np.log2(cfg.N) / cfg.hop   # 2 ch x (fft + ifft), real transforms
    return c


def _r(a, nd=6):
    return np.round(np.asarray(a, float), nd).tolist()


def build_cases():
    """Case tables for gen~ / JS parity: inputs + expected outputs from the prototype (compact, rounded to 6 digits)."""
    cfg = Cfg()
    fc = band_centres(cfg)
    rng = np.random.default_rng(42)
    cases = dict(meta=dict(B=cfg.B, K=cfg.K, fs=cfg.fs, f_lo=cfg.f_lo, f_hi=cfg.f_hi, N=cfg.N, thr_db=cfg.thr_db,
                           top_p=cfg.top_p, excl=cfg.excl, q_fac=cfg.q_fac, tau_min_ms=cfg.tau_min_ms,
                           tau_cyc=cfg.tau_cyc, bell_bw_fac=cfg.bell_bw_fac, bell_c=bell_scale(cfg),
                           note='r in dB, positive = cut; L, S in dB (mean-square of the band-pass output)'))
    node_sets = [[Node(True, 'low', 60.0, -1.0, 1.0), Node(True, 'high', 16000.0, -1.0, 1.0)],
                 [Node(True, 'bell', 1000.0, -0.5, 1.0), Node(True, 'bell', 1000.0, 1.0, 0.5), Node(True, 'high', 8000.0, 0.7, 2.0)],
                 [Node(True, 'bell', 250.0, 1.0, 1.0), Node(True, 'bell', 250.0, 1.0, 1.0), Node(False, 'bell', 100.0, 1.0, 1.0)]]
    cases['nodes'] = [dict(nodes=[vars(n) for n in ns], f=_r(fc, 4), w=_r(node_weights(ns, fc))) for ns in node_sets]
    i = np.arange(cfg.B)
    L = -30 - 0.15 * i + rng.uniform(-2, 2, cfg.B); L[30] += 12
    cases['smoothing'] = []
    for spread, focus in [(1.0, 0.0), (1.0, 1.0), (1.0, 0.5), (0.25, 0.5), (3.0, 0.5)]:
        M = smoothing_matrix(cfg, spread)
        mean = M @ L
        top = np.log(M @ np.exp(cfg.top_p * (L - L.max()))) / cfg.top_p + L.max()
        cases['smoothing'].append(dict(spread=spread, focus=focus, L=_r(L, 4), S_mean=_r(mean, 5), S_top=_r(top, 5),
                                       S=_r(reference_curve(L, cfg, spread, focus), 5)))
    cases['reductions'] = []
    nodes = node_sets[1]
    for smooth, max_cut, max_boost in [(0.5, 12.0, 6.0), (1.0, 24.0, 6.0), (-1.0, 12.0, 3.0)]:
        prm = Params(smooth=smooth, max_cut=max_cut, max_boost=max_boost, nodes=nodes, focus=0.5)
        Lt = np.full(cfg.B, -40.0); Lt[30] += 14; Lt[12] += 5; Lt[45] += 25
        S = reference_curve(Lt, cfg, 1.0, 0.5); w = node_weights(nodes, fc); e = Lt - S
        rsm = np.clip(smooth * w * knee(e, cfg.thr_db), -max_boost, max_cut)
        cases['reductions'].append(dict(smooth=smooth, max_cut=max_cut, max_boost=max_boost, thr_db=cfg.thr_db, spike_band=30,
                                        L=_r(Lt, 4), S=_r(S, 5), w=_r(w), e=_r(e, 5), r_smooth=_r(rsm, 5)))
    Lm = np.full(cfg.B, -40.0); Lsc = np.full(cfg.B, -120.0); Lsc[5] = -10; Lsc[6] = -40; Lsc[7] = -50; Lsc[8] = -90
    cases['space'] = dict(L=_r(Lm), Lsc=_r(Lsc), f=_r(space_f(Lsc, Lm, cfg)), space=0.5, max_cut=12.0,
                          r_space=_r(0.5 * 12.0 * space_f(Lsc, Lm, cfg)))
    cases['binmap'] = dict(fs=48000, N=2048, u=_r(bin_map(cfg), 5),
                           u_44100_first64=_r(bin_map(Cfg(fs=44100.0))[:64], 5), u_96000_first64=_r(bin_map(Cfg(fs=96000.0))[:64], 5))
    rs = np.zeros((64, 1)); rs[3:20] = 6.0; rs[20:] = 1.5
    cases['ar'] = []
    for att, rel in [(5.0, 120.0), (0.5, 10.0), (50.0, 1000.0)]:
        cases['ar'].append(dict(K=cfg.K, fs=cfg.fs, attack_ms=att, release_ms=rel, r=rs[:, 0].tolist(),
                                out=_r(ar_filter(rs, att, rel, cfg.K, cfg.fs)[:, 0], 6)))
    b, a = _bank_sos(cfg)
    cases['bands'] = dict(fc=_r(fc, 4), bp_b0=_r(b[:, 0], 9), bp_a1=_r(a[:, 1], 9), bp_a2=_r(a[:, 2], 9), env_a=_r(env_coeffs(cfg), 9))
    cases['bells'] = [dict(f0=float(f), gain_db=float(g), bw_oct=float(cfg.bell_bw_fac * cfg.oct_per_band),
                           b=_r(peaking_coeffs(f, g, cfg.bell_bw_fac * cfg.oct_per_band, cfg.fs)[0], 9),
                           a=_r(peaking_coeffs(f, g, cfg.bell_bw_fac * cfg.oct_per_band, cfg.fs)[1], 9))
                      for f, g in [(100.0, -6.0), (1000.0, -12.0), (10000.0, 3.0), (fc[0], -3.0)]]
    rn = np.zeros((1, cfg.B)); rn[0, 20] = 3.0; rn[0, 30] = 8.0; rn[0, 31] = 6.0; rn[0, 45] = 5.0
    Ln = -(i - 30.3) ** 2 * 0.5
    idx, dep = pick_notches(rn, Ln[None, :], cfg, count=4)
    fb = np.arange(0, 1025, 16) * cfg.fs / cfg.N
    cases['notch'] = dict(rn=_r(rn[0]), L=_r(Ln, 5), count=4, idx=_r(idx[0], 5), depth=_r(dep[0], 5),
                          shape=dict(fn=1500.0, depth=10.0, f=_r(fb, 3), db=_r(notch_shape_db(fb, 1500.0, 10.0, cfg), 5),
                                     half_oct=cfg.notch_half_oct, min_bins=cfg.notch_min_bins))
    return cases


# ---------------------------------------------------------------- measurement glue

def write_wav(path, x):
    import soundfile as sf
    sf.write(str(path), x, 48000, subtype='PCM_24')


def zero_vs_precise(x, sc, cfg, prm):
    """Difference of the two modes after aligning the Precise delay: RMS re the input and re the removed component."""
    pz = process(x, sc, cfg, prm, 'zero'); pp = process(x, sc, cfg, prm, 'precise')
    yp, xa = aligned(pp['y'], x, 'precise')
    yz = pz['y'][:len(yp)]
    d = yz - yp
    rms = lambda a: float(np.sqrt(np.mean(a ** 2)) + 1e-300)
    removed = rms(xa - yp)
    return dict(rms_diff_db_re_input=20 * np.log10(rms(d) / rms(xa)), diff_re_removed_db=20 * np.log10(rms(d) / removed),
                removed_db_re_input=20 * np.log10(removed / rms(xa)))


def cut_timing(mode, main, sc, cfg, prm, onset, band=(40.0, 75.0), thresh_db=-1.0):
    """ms after (negative = before) the sidechain onset at which the band amplitude of the processed main first drops by 1 dB."""
    from scipy import signal as sg
    p = process(main, sc, cfg, prm, mode)
    y, x = aligned(p['y'], main, mode)
    sos = sg.butter(2, band, btype='bandpass', fs=cfg.fs, output='sos')
    ay = np.abs(sg.hilbert(sg.sosfiltfilt(sos, y[:, 0]))); ax = np.abs(sg.hilbert(sg.sosfiltfilt(sos, x[:len(y), 0])))
    k = int(0.002 * cfg.fs)
    ratio = 20 * np.log10(np.convolve(ay, np.ones(k) / k, 'same') / np.convolve(ax, np.ones(k) / k, 'same') + 1e-12)
    a, b = onset - int(0.06 * cfg.fs), onset + int(0.4 * cfg.fs)
    hit = np.nonzero(ratio[a:b] < thresh_db)[0]
    return float((hit[0] + a - onset) / cfg.fs * 1e3) if len(hit) else float('inf')


# ---------------------------------------------------------------- drivers

def _jsonable(o):
    if isinstance(o, dict):
        return {k: _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return round(float(o), 3) if np.isfinite(o) else str(o)
    if isinstance(o, np.integer):
        return int(o)
    return o


def run_decide():
    import smothe_decide as d
    res = {}
    for name in ['d_detector', 'd_bank_q', 'd_qfac_resonance', 'd_tau', 'd_kernel_focus', 'd_B', 'd_K', 'd_space', 'd_LA',
                 'd_order', 'd_bell', 'd_notches', 'd_notch_freq_error']:
        res[name] = getattr(d, name)()
        print(name, len(res[name]), 'rows')
    OUT.mkdir(exist_ok=True)
    (OUT / 'decisions.json').write_text(json.dumps(_jsonable(res), indent=1))
    return res


def run_measure(wavs=True):
    from smothe_signals import saw_pad, sweep_noise, vocal, kick_bass, resonance_pink
    from smothe_metrics import null_residual_db
    cfg = Cfg()
    OUT.mkdir(exist_ok=True)
    R = {}
    pad = saw_pad(6.0)
    # 1. null tests
    zero0 = process(pad, None, cfg, Params(smooth=0.0), 'zero')['y']
    p0 = process(pad, None, cfg, Params(smooth=0.0), 'precise')['y']
    y32 = apply_precise(pad, np.zeros((len(pad) // cfg.K, cfg.B)), cfg, dtype=np.float32)
    R['null'] = dict(zero_exact=bool(np.array_equal(zero0, pad)), precise_float64_residual_dbfs=null_residual_db(p0, pad, 1984),
                     precise_float32_residual_dbfs=null_residual_db(y32, pad, 1984))
    # 2. cut accuracy on a +12 dB resonance on pink noise (Smooth 100 %, Focus 50 %)
    prm = Params(smooth=1.0, focus=0.5, nodes=[], max_cut=24.0)
    R['accuracy'] = []
    for f0 in (float(band_centres(cfg)[i]) for i in (20, 33, 46)):
        for mode in ('zero', 'precise'):
            R['accuracy'].append(dict(mode=mode, f0=round(f0), **cut_accuracy(mode, f0, cfg, prm, dur=5.0, seed=1)))
    # 3. five test signals through both modes
    bass, kick = kick_bass(8.0)
    ref, res = resonance_pink(6 * 48000, float(band_centres(cfg)[33]), 12.0, 0.3, 1)
    dflt = Params(smooth=0.7, focus=0.5)
    cases = {'saw_pad': (pad, None, dflt), 'sweep_noise': (sweep_noise(6.0), None, dflt), 'vocal': (vocal(6.0), None, dflt),
             'kick_bass': (bass, kick, Params(smooth=0.0, space=0.8, nodes=[], max_cut=12.0)),
             'pink_resonance': (res, None, Params(smooth=1.0, focus=0.5, nodes=[], max_cut=24.0))}
    R['signals'] = {}
    for name, (x, sc, prm_) in cases.items():
        pz = process(x, sc, cfg, prm_, 'zero'); pp = process(x, sc, cfg, prm_, 'precise')
        m = zero_vs_precise(x, sc, cfg, prm_)
        R['signals'][name] = dict(mean_cut_db=float(pz['r'].mean()), max_cut_db=float(pz['r'].max()), **m)
        if wavs:
            write_wav(OUT / f'{name}_in.wav', x)
            if sc is not None:
                write_wav(OUT / f'{name}_sc.wav', sc)
            write_wav(OUT / f'{name}_zero.wav', pz['y'])
            write_wav(OUT / f'{name}_precise.wav', pp['y'])
            write_wav(OUT / f'{name}_delta_precise.wav', np.concatenate([np.zeros((1984, 2)), x[:-1984]]) - pp['y'])
    pn = replace_params(dflt, notches=True)
    R['signals']['saw_pad_notches'] = zero_vs_precise(pad, None, cfg, pn)
    # 4. transient behaviour of the apply paths and of the Space timing
    R['preecho'] = {m: {k: v for k, v in static_preecho(m, kick, 12.0, 40.0, 90.0, cfg).items() if k != 'y'} for m in ('zero', 'precise')}
    _, ka = kick_bass(3.0)
    k1 = np.zeros_like(ka); k1[24000:48000] = ka[24000:48000]
    steady = np.tile((0.5 * np.sin(2 * np.pi * 55.0 * np.arange(144000) / 48000))[:, None], (1, 2))
    ps = Params(smooth=0.0, space=1.0, nodes=[], max_cut=12.0, space_attack_ms=5.0)
    zt = cut_timing('zero', steady, k1, cfg, ps, 24000)
    R['space_timing_ms'] = dict(zero=zt, precise_la0=cut_timing('precise', steady, k1, Cfg(la_ms=0.0), ps, 24000) - zt,
                                precise_la5=cut_timing('precise', steady, k1, Cfg(la_ms=5.0), ps, 24000) - zt,
                                precise_la10=cut_timing('precise', steady, k1, Cfg(la_ms=10.0), ps, 24000) - zt,
                                note='zero = absolute (zero-phase band filter smears), precise = relative to zero')
    # 5. operation counts
    R['ops'] = {'default_mid_no_sc': op_counts(cfg, 1.0, False, 0), 'with_sc_and_4_notch_bells': op_counts(cfg, 1.0, True, 4),
                'spread_3oct': op_counts(cfg, 3.0, False, 0), 'spread_025oct': op_counts(cfg, 0.25, False, 0)}
    (OUT / 'results.json').write_text(json.dumps(_jsonable(R), indent=1))
    return R


def replace_params(prm, **kw):
    import dataclasses
    return dataclasses.replace(prm, **kw)


def run_export():
    path = HERE.parent / 'smothe_cases.json'
    c = build_cases()
    txt = json.dumps(c, separators=(',', ':'))
    path.write_text(txt)
    print('wrote', path, round(len(txt) / 1024, 1), 'KB')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else 'all'
    if cmd in ('decide', 'all'):
        run_decide()
    if cmd in ('measure', 'all'):
        print(json.dumps(_jsonable(run_measure()), indent=1)[:6000])
    if cmd in ('export', 'all'):
        run_export()


if __name__ == '__main__':
    main()
