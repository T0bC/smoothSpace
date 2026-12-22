"""Decision sweeps: every constant chosen for the device is backed by a table produced here (smothe_sim.py decide).

Each function returns a list of row dicts (JSON-friendly). Stochastic inputs use fixed seeds.
"""
from dataclasses import replace

import numpy as np
from scipy import signal
from scipy.signal import lfilter

from smothe_dsp import (Cfg, Params, analyse, analysis_bank, band_centres, band_index, band_freq, bell_gains,
                        bell_taps, peaking_coeffs, control_run, reductions, ar_filter, space_f, knee, apply_precise,
                        apply_zero, sharpness, pick_notches, reference_curve, _bank_sos, env_coeffs, bin_gains_db)
from smothe_sim import process, aligned, cut_accuracy
from smothe_signals import pink_noise, resonance_pink, saw_pad, vocal, sweep_noise, kick_bass
from smothe_metrics import band_levels_db

FS = 48000.0


def _pink_pair(n, seed=0):
    rng = np.random.default_rng(seed)
    return np.stack([pink_noise(n, rng, 0.1), pink_noise(n, rng, 0.1)], 1)


def d_detector():
    """Detector input vs the true linked level ('power' = mean of channel mean-squares)."""
    rng = np.random.default_rng(4)
    pad = saw_pad(3.0); voc = vocal(3.0)
    pk = _pink_pair(3 * 48000)
    anti = np.stack([pad[:, 0], -0.7 * pad[:, 0] + 0.3 * pad[:, 1]], 1)               # wide: right mostly out of phase with left
    sigs = dict(saw_pad=pad, vocal=voc, pink_stereo=pk, anti_phase_pad=anti)
    rows = []
    for name, x in sigs.items():
        ref = analyse(x, Cfg(), 'power')
        for mode, banks in [('mid', 1), ('smax', 1), ('lvlmax', 2)]:
            L = analyse(x, Cfg(), mode)
            sel = (ref[40:] > -80)                                                       # ignore start-up and silent cells
            d = (L[40:] - ref[40:])[sel]
            rows.append(dict(signal=name, detector=mode, banks=banks, mean_offset_db=round(float(d.mean()), 2),
                             std_db=round(float(d.std()), 2), p95_abs_db=round(float(np.percentile(np.abs(d - d.mean()), 95)), 2)))
    return rows


def d_bank_q():
    """Analysis band-pass bandwidth (in band spacings): power flatness of the bank vs frequency and pink-noise fluctuation."""
    rows = []
    for qf in (0.7, 1.0, 1.4, 2.0):
        cfg = Cfg(q_fac=qf)
        b, a = _bank_sos(cfg)
        f = np.geomspace(50, 15000, 2000)
        tot = np.zeros_like(f)
        for i in range(cfg.B):
            tot += abs(signal.freqz(b[i], a[i], worN=f, fs=FS)[1]) ** 2
        db = 10 * np.log10(tot)
        L = analysis_bank(pink_noise(48000 * 4, np.random.default_rng(1), 0.1), cfg)[200:]
        rows.append(dict(q_fac=qf, ripple_pp_db=round(float(db.max() - db.min()), 2),
                         pink_std_db_mid=round(float(L[:, 20:50].std(axis=0).mean()), 2),
                         pink_std_db_low=round(float(L[:, 2:10].std(axis=0).mean()), 2)))
    return rows


def _pink_false_cut(cfg, prm, seed=0, dur=4.0):
    n = int(dur * FS)
    L = analyse(_pink_pair(n, seed), cfg)
    r = control_run(L, np.full_like(L, -120.0), cfg, prm)['r'][L.shape[0] // 4:]
    return r


def d_kernel_focus():
    """Centre zone, Focus, soft-top sharpness p, threshold: commanded cut on a +12 dB resonance vs false cut on plain pink."""
    rows = []
    f0 = float(band_centres(Cfg())[33])
    n = int(4 * FS)
    _, res = resonance_pink(n, f0, 12.0, 0.3, 0)
    for excl, focus, p, thr in [(e, f, 0.4, 1.5) for e in (-1, 0, 1, 2) for f in (0.0, 0.5)] + \
                               [(1, f, p, 1.5) for f in (0.0, 0.25, 0.5, 0.75, 1.0) for p in (0.2, 0.4, 0.8)] + \
                               [(1, 0.5, 0.4, t) for t in (0.0, 1.5, 3.0)]:
        cfg = Cfg(excl=excl, top_p=p, thr_db=thr)
        prm = Params(smooth=1.0, focus=focus, nodes=[], max_cut=24.0)
        L = analyse(res, cfg)
        r = control_run(L, np.full_like(L, -120.0), cfg, prm)['r'][L.shape[0] // 4:]
        rp = _pink_false_cut(cfg, prm)
        i = 33
        rows.append(dict(excl=excl, focus=focus, top_p=p, thr_db=thr, resonance_cut_db=round(float(r[:, i].mean()), 2),
                         false_cut_mean_db=round(float(rp.mean()), 3), false_cut_p95_db=round(float(np.percentile(rp, 95)), 2),
                         selectivity=round(float(r[:, i].mean() / max(rp.mean(), 1e-3)), 1)))
    return rows


def d_B():
    """Band count: resonance residual (Precise) and mean spectral error on pink, plus biquads per sample."""
    rows = []
    for B in (30, 40, 60, 90):
        cfg = Cfg(B=B)
        prm = Params(smooth=1.0, focus=0.0, nodes=[], max_cut=24.0)
        for bw in (0.15, 0.3):
            ms = []
            for f0 in (250.0, 1000.0, 4000.0):
                m = cut_accuracy('precise', f0, cfg, prm, dur=4.0, seed=1, bw_oct=bw)
                ms.append((m['excess_before'], m['excess_after'], m['commanded']))
            ms = np.array(ms)
            rows.append(dict(B=B, res_bw_oct=bw, excess_before=round(float(ms[:, 0].mean()), 1),
                             excess_after=round(float(ms[:, 1].mean()), 1), commanded=round(float(ms[:, 2].mean()), 1),
                             biquads_zero=B * 3, ))
    return rows


def d_K():
    """Control interval: error of the A/R'd reduction trace vs K = 1 at the fastest attack (0.5 ms), gated resonance burst."""
    f0 = float(band_centres(Cfg())[33])
    n = int(1.6 * FS)
    ref, res = resonance_pink(n, f0, 12.0, 0.3, 3)
    gate = np.zeros(n); gate[int(0.5 * FS):int(1.0 * FS)] = 1.0
    gate = np.convolve(gate, np.ones(48) / 48, 'same')
    x = ref + gate[:, None] * (res - ref)
    prm = Params(smooth=1.0, focus=0.0, nodes=[], attack_ms=0.5, release_ms=10.0, max_cut=24.0)
    traces = {}
    for K in (1, 8, 16, 32, 64, 128, 256):
        cfg = Cfg(K=K)
        L = analyse(x, cfg)
        r = control_run(L, np.full_like(L, -120.0), cfg, prm)['r'][:, 33]
        full = np.concatenate([np.zeros(K), np.repeat(r, K)])[:n]                         # tick m acts from block m + 1
        traces[K] = full
    rows = []
    seg = slice(int(0.45 * FS), int(1.3 * FS))
    for K, t in traces.items():
        e = t[seg] - traces[1][seg]
        rows.append(dict(K=K, ms=round(K / FS * 1e3, 2), rms_err_db=round(float(np.sqrt(np.mean(e ** 2))), 3),
                         max_err_db=round(float(np.abs(e).max()), 2), control_ops_rel=round(32 / K, 2)))
    return rows


def d_space():
    """Space f(): contrast (cut during the kick vs between kicks), HF leakage and sidechain-level invariance."""
    bass, kick = kick_bass(4.0)
    cfg = Cfg()
    L = analyse(bass, cfg)
    beat_t = int(0.5 * FS) // cfg.K
    fc = band_centres(cfg)
    low = (fc > 40) & (fc < 110)
    hf = (fc > 1000) & (fc < 5000)

    def variants(Lsc, L):
        t = np.clip((Lsc + 70) / 30, 0, 1)
        m = np.clip((Lsc - L + 12) / 24, 0, 1)
        rel = Lsc - Lsc.max(axis=1, keepdims=True)
        return dict(A_absolute_ramp=t * t * (3 - 2 * t),                                 # no presence gate
                    B_relative_to_main=m * m * (3 - 2 * m) * np.clip((Lsc + 85) / 15, 0, 1),
                    C_sc_shape_only=np.clip((rel + 40) / 30, 0, 1) * np.clip((Lsc + 85) / 15, 0, 1),
                    D_chosen_absolute_x_presence=space_f(Lsc, L))

    out = []
    for gain_db in (0.0, -12.0):
        sc = kick * 10 ** (gain_db / 20)
        Lsc = analyse(sc, cfg)
        for name, f in variants(Lsc, L).items():
            r = ar_filter(0.5 * 12.0 * f, 10.0, 200.0, cfg.K, cfg.fs)
            on = np.zeros(len(r), bool); off = np.zeros(len(r), bool)
            for b in range(1, 7):
                on[b * beat_t + 20:b * beat_t + 150] = True                              # 13 ms .. 100 ms after the hit
                off[(b + 1) * beat_t - 60:(b + 1) * beat_t - 5] = True                  # just before the next hit
            out.append(dict(sc_gain_db=gain_db, variant=name, cut_low_during_kick=round(float(r[on][:, low].mean()), 2),
                            cut_low_between=round(float(r[off][:, low].mean()), 2),
                            cut_hf_during_kick=round(float(r[on][:, hf].mean()), 2)))
    return out


def d_LA():
    """Look-ahead of the Precise gain: overshoot of a gated resonance onset and pre-onset dip of the background."""
    f0 = float(band_centres(Cfg())[33])
    n = int(2.4 * FS)
    ref, res = resonance_pink(n, f0, 12.0, 0.3, 5)
    on = int(1.0 * FS)
    gate = np.zeros(n); gate[on:] = 1.0
    gate = np.convolve(gate, np.ones(24) / 24, 'same')
    x = ref + gate[:, None] * (res - ref)
    cfgb = Cfg()
    b, a = _bank_sos(cfgb)
    bp = (b[33], a[33])

    def env_db(sig):
        e = lfilter(*bp, sig) ** 2
        k = 48
        e = np.convolve(e, np.ones(k) / k, 'same')
        return 10 * np.log10(e + 1e-12)

    rows = []
    for mode, la in [('zero', 0.0)] + [('precise', la) for la in (0.0, 2.0, 5.0, 10.0, 15.0, 20.0)]:
        cfg = replace(Cfg(), la_ms=la)
        prm = Params(smooth=1.0, focus=0.0, nodes=[], attack_ms=5.0, release_ms=120.0, max_cut=24.0)
        p = process(x, None, cfg, prm, mode)
        y, xa = aligned(p['y'], x, mode)
        ey = env_db(y[:, 0]); ex = env_db(xa[:, 0])
        settled = ey[on + int(0.5 * FS):on + int(0.9 * FS)].mean()
        peak = ey[on - 100:on + int(0.1 * FS)].max()
        pre = (ey[on - int(0.015 * FS):on - int(0.002 * FS)] - ex[on - int(0.015 * FS):on - int(0.002 * FS)]).mean()
        rows.append(dict(mode=mode, la_ms=la, overshoot_db=round(float(peak - settled), 2), pre_onset_dip_db=round(float(pre), 2)))
    return rows


def d_order():
    """Does Space / Smooth order matter? Parallel (both from the input analysis) vs Smooth analysing the Space-cut signal."""
    bass, kick = kick_bass(4.0)
    pad = saw_pad(4.0)
    x = 0.5 * bass + 0.5 * pad
    cfg = Cfg()
    L = analyse(x, cfg); Lsc = analyse(kick, cfg)
    prm = Params(smooth=0.7, space=0.7, nodes=[], max_cut=18.0, focus=0.5)
    red = reductions(L, Lsc, cfg, prm)
    L2 = L - red['r_space']                                                              # Space first, Smooth sees its result
    red2 = reductions(L2, Lsc, cfg, prm)
    d = red2['r_smooth'] + red['r_space'] - (red['r_smooth'] + red['r_space'])
    d_s = red2['r_smooth'] - red['r_smooth']
    return [dict(max_abs_diff_db=round(float(np.abs(d).max()), 2), rms_diff_db=round(float(np.sqrt(np.mean(d ** 2))), 3),
                 rms_total_r_db=round(float(np.sqrt(np.mean((red['r_smooth'] + red['r_space']) ** 2))), 3),
                 smooth_only_rms_diff_db=round(float(np.sqrt(np.mean(d_s ** 2))), 3))]


def _tone_scene(n, tones, rng, noise_rms=0.1):
    x = np.stack([pink_noise(n, rng, noise_rms), pink_noise(n, rng, noise_rms)], 1)
    fr, p = signal.welch(x[:, 0], FS, nperseg=16384)
    t = np.arange(n) / FS
    for f in tones:
        psd = np.interp(f, fr, p)
        bw = f * (2 ** (1 / 12) - 2 ** (-1 / 12))
        A = np.sqrt(2 * psd * bw * 10 ** (12 / 10))                                     # tone power 12 dB over the 1/6-oct noise
        x += A * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28))[:, None]
    return x


def tone_excess_db(y, tones):
    """Mean over tones of the tone peak over the median of the surrounding FFT bins (+-1/3 oct, excluding +-0.08 oct)."""
    n = len(y)
    X = 20 * np.log10(np.abs(np.fft.rfft(y * np.hanning(n))) + 1e-12)
    f = np.maximum(np.arange(len(X)) * FS / n, 1e-3)
    out = []
    for t in tones:
        near = np.abs(f - t) < t * 0.004
        ring = (np.abs(np.log2(f / t)) < 1 / 3) & (np.abs(np.log2(f / t)) > 0.08)
        out.append(X[near].max() - np.median(X[ring]))
    return float(np.mean(out))


def d_notches():
    """Notch count and width: mean tone-excess reduction (dB, Precise, Smooth 100 %) for k well-separated tones on pink noise
    (tones 0.5 oct apart from 330 Hz, +12 dB over the band noise), plus the 10-tone random scene."""
    rows = []
    for k in (2, 4, 6, 8):
        tones = np.round(330.0 * 2 ** (0.5 * np.arange(k)) / 7.0) * 7.0 + 3.0
        x = _tone_scene(int(5 * FS), tones, np.random.default_rng(9))
        keep = slice(int(1.5 * FS), None)
        base = tone_excess_db(x[keep, 0], tones)
        for count, half in [(0, 0.05)] + [(c, h) for c in (2, 4, 6, 8) for h in (1 / 40, 1 / 20, 1 / 12)]:
            cfg = replace(Cfg(), notch_count=max(count, 1), notch_half_oct=half)
            prm = Params(smooth=1.0, focus=0.0, nodes=[], max_cut=24.0, notches=count > 0)
            p = process(x, None, cfg, prm, 'precise'); y, _ = aligned(p['y'], x, 'precise')
            rows.append(dict(tones=k, notches=count, half_oct=round(half, 4) if count else 0.0,
                             tone_reduction_db=round(base - tone_excess_db(y[keep, 0], tones), 1)))
    return rows


def d_notch_freq_error():
    """Band-domain notch frequency estimate (parabola on the band levels) vs the true tone frequency, in cents."""
    cfg = Cfg()
    rng = np.random.default_rng(2)
    rows = []
    errs = []
    for f in np.exp(rng.uniform(np.log(200), np.log(10000), 40)):
        x = np.sin(2 * np.pi * f * np.arange(int(0.8 * FS)) / FS)
        L = analysis_bank(x, cfg)[-2:-1]
        i = int(np.argmax(L[0]))
        rn = np.zeros_like(L); rn[0, i] = 1.0
        idx, _ = pick_notches(rn, L, cfg, count=1)
        errs.append(1200 * np.log2(band_freq(idx[0, 0], cfg) / f))
    errs = np.array(errs)
    rows.append(dict(n=len(errs), rms_cents=round(float(np.sqrt(np.mean(errs ** 2))), 1), max_abs_cents=round(float(np.abs(errs).max()), 1),
                     mean_cents=round(float(errs.mean()), 1)))
    return rows


def d_bell():
    """Zero Latency bell width: mismatch of the realised cascade response to the Precise interpolated reduction curve."""
    rng = np.random.default_rng(6)
    rows = []
    for fac in (1.0, 1.5, 2.0, 3.0):
        cfg = Cfg(bell_bw_fac=fac)
        fc = band_centres(cfg)
        errs = []; maxg = 0.0
        for trial in range(12):
            r = np.zeros(cfg.B)
            for _ in range(3):
                c = rng.uniform(8, 50); w = rng.uniform(0.8, 3.0); amp = rng.uniform(3, 12)
                r += amp * np.exp(-0.5 * ((np.arange(cfg.B) - c) / w) ** 2)
            g = bell_gains(r[None, :], cfg)[0]
            maxg = max(maxg, np.abs(g).max())
            f = np.geomspace(fc[4], fc[56], 600)
            h = np.ones(len(f), complex)
            for i in range(cfg.B):
                b, a = peaking_coeffs(fc[i], g[i], fac * cfg.oct_per_band, cfg.fs)
                h *= signal.freqz(b, a, worN=f, fs=cfg.fs)[1]
            target = -np.interp(band_index(f, cfg), np.arange(cfg.B), r)
            errs.append(20 * np.log10(abs(h)) - target)
        e = np.concatenate(errs)
        rows.append(dict(bell_bw_fac=fac, rms_err_db=round(float(np.sqrt(np.mean(e ** 2))), 2),
                         max_abs_err_db=round(float(np.abs(e).max()), 2), max_bell_gain_db=round(float(maxg), 1)))
    return rows


def d_tau():
    """Envelope time constant rule tau = max(tau_min, tau_cyc / f): fluctuation on pink vs resonance cut / false cut."""
    f0 = float(band_centres(Cfg())[33])
    n = int(4 * FS)
    _, res = resonance_pink(n, f0, 12.0, 0.3, 0)
    rows = []
    for tmin, cyc in [(2.0, 1.5), (5.0, 1.5), (5.0, 3.0), (10.0, 3.0), (10.0, 6.0), (20.0, 6.0)]:
        cfg = Cfg(tau_min_ms=tmin, tau_cyc=cyc)
        prm = Params(smooth=1.0, focus=0.5, nodes=[], max_cut=24.0)
        L = analyse(res, cfg)
        r = control_run(L, np.full_like(L, -120.0), cfg, prm)['r'][L.shape[0] // 4:]
        rp = _pink_false_cut(cfg, prm)
        rows.append(dict(tau_min_ms=tmin, tau_cyc=cyc, resonance_cut_db=round(float(r[:, 33].mean()), 2),
                         false_cut_mean_db=round(float(rp.mean()), 3), selectivity=round(float(r[:, 33].mean() / rp.mean()), 1),
                         tau_ms_at_100hz=round(max(tmin, cyc / 100 * 1e3), 1), tau_ms_at_1k=round(max(tmin, cyc / 1000 * 1e3), 1)))
    return rows


def d_qfac_resonance():
    f0 = float(band_centres(Cfg())[33])
    n = int(4 * FS)
    _, res = resonance_pink(n, f0, 12.0, 0.3, 0)
    rows = []
    for qf in (0.7, 1.0, 1.4, 2.0):
        cfg = Cfg(q_fac=qf)
        prm = Params(smooth=1.0, focus=0.5, nodes=[], max_cut=24.0)
        L = analyse(res, cfg)
        r = control_run(L, np.full_like(L, -120.0), cfg, prm)['r'][L.shape[0] // 4:]
        rp = _pink_false_cut(cfg, prm)
        rows.append(dict(q_fac=qf, resonance_cut_db=round(float(r[:, 33].mean()), 2), false_cut_mean_db=round(float(rp.mean()), 3),
                         selectivity=round(float(r[:, 33].mean() / rp.mean()), 1)))
    return rows
