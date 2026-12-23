"""Tracking-notch retune study: the reference notch chain with its constants exposed, plus scenes and measurements.

What: NotchCfg holds every candidate knob; NotchCfg() reproduces the reference chain (smothe_dsp.control_run /
apply_precise) exactly, before() the earlier constants (OLD), the baseline the candidates are measured against. effective_cut_db says how much of a nominal notch depth a steady sine really loses in the
Hann / Hann STFT. Run `conda run -n m4l-dev python test/sim/smothe_notch_study.py [base|cand|budget|final|gen]`.
Why: sharp tones are cut far less than the nominal depth; candidates are compared here before the device changes.
"""
import sys
from dataclasses import dataclass, replace

import numpy as np

from smothe_dsp import (Cfg, Params, analyse, reductions, combine, ar_filter, pick_notches, track_slots, range_mask,
                        band_centres, band_freq, knee, bin_gains_db, gain_delay, reference_curve, _one_pole_time,
                        node_weights)
from smothe_signals import pink_noise, saw_pad, vocal

FS = 48000.0


@dataclass
class NotchCfg:
    sharp_lo: float = 1.0          # dB prominence where sharpness starts
    sharp_span: float = 5.0        # dB from 0 to 1
    half_oct: float = 1 / 20       # shape half width in octaves (floor: min_bins)
    min_bins: float = 1.5          # shape half width floor in bins
    flat: float = 0.0              # flat fraction of the half width (0 = plain Hann)
    drive_exp: float = 0.7         # notch drive = Smooth ** drive_exp (1 = linear)
    focus_fac: float = 1.0         # Focus used for the notch excess = focus_fac * Focus
    offset_db: float = 2.0         # added to the notch excess of sharp peaks
    width_gain: bool = True        # add 10 log10(band_Hz / Wf) to the excess
    gain_min_bins: float = 0.0     # bins used for that gain term (0 = min_bins)
    depth_mul: float = 1.5         # shape depth multiplier (makes up the window loss)
    mul_fade: bool = True          # fade the multiplier out with the width: (min_bins / half width in bins) ** 2
    prom: str = 'max'              # prominence over the higher ('max') or the average ('mean') flank
    prom_excess: float = None      # notch excess is at least (prominence over the higher flank + this), None = off


OLD = dict(sharp_lo=2.5, drive_exp=1.0, offset_db=0.0, depth_mul=1.0, mul_fade=False)


def before(**kw):
    """The earlier constants (OLD), with single knobs overridden."""
    return NotchCfg(**{**OLD, **kw})


def sharpness_p(L, lo, span, prom='max'):
    """Sharpness 0..1 of each band: prominence over the bands two away, smoothstep from lo over span dB."""
    L = np.asarray(L, float)
    P = np.zeros_like(L)
    flank = np.maximum(L[..., :-4], L[..., 4:]) if prom == 'max' else 0.5 * (L[..., :-4] + L[..., 4:])
    P[..., 2:-2] = L[..., 2:-2] - flank
    t = np.clip((P - lo) / span, 0, 1)
    s = t * t * (3 - 2 * t)
    s[..., :2] = 0.0
    s[..., -2:] = 0.0
    return s


def half_width_hz(fn, cfg, nc, bins=None):
    """Notch half width in Hz around fn."""
    return np.maximum(fn * (2 ** nc.half_oct - 1), (bins or nc.min_bins) * cfg.fs / cfg.N)


def shape_db(f, fn, depth, wf, flat):
    """Cut in dB at f: full depth within flat * wf of fn, raised cosine to 0 at wf."""
    x = np.abs(np.asarray(f, float) - fn) / wf
    u = np.clip((x - flat) / (1.0 - flat), 0.0, 1.0)
    return depth * 0.5 * (1 + np.cos(np.pi * u))


def depth_factor(wf, cfg, nc):
    """Multiplier on the slot depth for a notch of half width wf Hz."""
    if not nc.mul_fade:
        return nc.depth_mul
    return 1.0 + (nc.depth_mul - 1.0) * (nc.min_bins * cfg.fs / cfg.N / wf) ** 2


def effective_cut_db(depth, f0, cfg, nc):
    """Level lost by a steady sine at f0: per-bin gains averaged with the squared Hann spectrum as weight."""
    k = np.arange(cfg.N // 2 + 1)
    d = k - f0 * cfg.N / cfg.fs
    w = np.abs(0.5 * np.sinc(d) + 0.25 * np.sinc(d - 1) + 0.25 * np.sinc(d + 1)) ** 2
    g = 10 ** (-shape_db(k * cfg.fs / cfg.N, f0, depth * depth_factor(half_width_hz(f0, cfg, nc), cfg, nc),
                          half_width_hz(f0, cfg, nc), nc.flat) / 20)
    return float(-20 * np.log10(np.sum(w * g) / np.sum(w)))


def control_variant(L, cfg, prm, nc):
    """control_run with notches, the notch constants taken from nc. Also returns sh and rn_open (before A/R)."""
    red = reductions(L, np.full_like(L, -120.0), cfg, prm)
    mask = range_mask(cfg, prm.range_lo, prm.range_hi)
    r_s = red['r_smooth']
    Lf = _one_pole_time(np.asarray(L, float), 0.05, cfg)
    sh = sharpness_p(Lf, nc.sharp_lo, nc.sharp_span, nc.prom)
    fcb = band_centres(cfg)
    band_hz = fcb * (2 ** (cfg.oct_per_band / 2) - 2 ** (-cfg.oct_per_band / 2))
    gain_db = 10 * np.log10(np.maximum(band_hz / half_width_hz(fcb, cfg, nc, nc.gain_min_bins or None), 1.0))
    e = red['e']
    if nc.focus_fac != 1.0:
        e = L - reference_curve(L, cfg, prm.spread, prm.focus * nc.focus_fac)
    e = e + (gain_db if nc.width_gain else 0.0) + nc.offset_db
    if nc.prom_excess is not None:
        P = np.zeros_like(Lf)
        P[..., 2:-2] = Lf[..., 2:-2] - np.maximum(Lf[..., :-4], Lf[..., 4:])
        e = np.where(P > 0, np.maximum(e, P + nc.prom_excess), e)
    drive = np.sign(prm.smooth) * abs(prm.smooth) ** nc.drive_exp
    rn_full = np.clip(drive * red['w'] * knee(e, cfg.thr_db), 0.0, prm.max_cut)
    rn = np.where(r_s > 0, rn_full * sh, 0.0)
    r_s = r_s * (1.0 - sh)
    rnn = ar_filter(rn, prm.attack_ms, prm.release_ms, cfg.K, cfg.fs) * mask
    idx, depth = pick_notches(rnn, Lf, cfg)
    idx, depth = track_slots(idx, np.minimum(depth, prm.max_cut) * prm.mix)
    rs = ar_filter(r_s, prm.attack_ms, prm.release_ms, cfg.K, cfg.fs)
    r = combine(rs, np.zeros_like(rs), prm) * mask
    return dict(red, r=r, notches=(idx, depth), sh=sh, rn_open=rn, rnn=rnn)


def frame_gains_db(r, notches, n, cfg, nc):
    """(frames, bins) cut in dB of every STFT frame, with the reference gain delay."""
    N, hop, K = cfg.N, cfg.hop, cfg.K
    F = (n - 1 + N - hop) // hop + 1
    s = np.arange(F) * hop - (N - hop)
    D = gain_delay(cfg, 'centre', int(round(cfg.la_ms * 1e-3 * cfg.fs)))
    m = np.floor((s + N - 64 - D + 1) / K).astype(int) - 1
    ok = m >= 0
    mm = np.clip(m, 0, r.shape[0] - 1)
    G = bin_gains_db(np.where(ok[:, None], r[mm], 0.0), cfg)
    fb = np.arange(N // 2 + 1) * cfg.fs / N
    idx, dep = notches
    for j in range(idx.shape[1]):
        on = np.nonzero(ok & (dep[mm, j] > 0))[0]
        if not len(on):
            continue
        fn = band_freq(idx[mm[on], j], cfg)[:, None]
        wf = half_width_hz(fn, cfg, nc)
        G[on] += shape_db(fb[None, :], fn, depth_factor(wf, cfg, nc) * dep[mm[on], j][:, None], wf, nc.flat)
    return G


def apply_gains(x2, G, cfg):
    """STFT apply of the per-frame cuts G (dB); output delayed by lat_p like the reference apply."""
    N, hop = cfg.N, cfg.hop
    n = len(x2)
    F = len(G)
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
    g = 10.0 ** (-G / 20.0)
    out = np.zeros((n, 2))
    total = (F - 1) * hop + N
    for ch in range(2):
        xp = np.zeros(total)
        xp[N - hop:N - hop + n] = x2[:, ch]
        fr = np.lib.stride_tricks.sliding_window_view(xp, N)[::hop][:F]
        fo = np.fft.irfft(np.fft.rfft(fr * w, axis=-1) * g, N, axis=-1) * w
        acc = np.zeros(total)
        for k in range(F):
            acc[k * hop:k * hop + N] += fo[k]
        out[cfg.lat_p:, ch] = acc[N - hop:N - hop + n][:n - cfg.lat_p] / (np.sum(w ** 2) / hop)
    return out


def apply_variant(x2, r, notches, cfg, nc):
    """Reference Precise apply with the notch shape of nc."""
    return apply_gains(x2, frame_gains_db(r, notches, len(x2), cfg, nc), cfg)


def tone_cut_db(x, y):
    """Energy lost from x to y in dB."""
    return float(10 * np.log10(np.sum(np.square(x)) / np.sum(np.square(y))))


# ---------------------------------------------------------------- scenes

DUR = 4.0
KEEP = slice(int(1.0 * FS), int(3.8 * FS))


def _noise(n, seed):
    p = pink_noise(n, np.random.default_rng(seed), 0.1)
    return p


def _amp(noise, f):
    """Sine amplitude whose power is 12 dB over the noise power in the sixth octave around f."""
    P = np.abs(np.fft.rfft(noise)) ** 2 * 2 / len(noise) ** 2
    fr = np.fft.rfftfreq(len(noise), 1 / FS)
    m = np.abs(np.log2(np.maximum(fr, 1e-3) / f)) <= 1 / 12
    return np.sqrt(2 * P[m].sum() * 10 ** 1.2)


def scene(kind, freqs, seed=9):
    """(noise, [tone signals], [instantaneous frequency]) mono. kind: 'steady' | 'vib' | 'glide'."""
    n = int(DUR * FS)
    t = np.arange(n) / FS
    noise = _noise(n, seed)
    rng = np.random.default_rng(seed + 1)
    tones, inst = [], []
    for f in freqs:
        if kind == 'vib':
            fi = f * 2 ** (50 / 1200 * np.sin(2 * np.pi * 5 * t))
        elif kind == 'glide':
            fi = f * 2 ** (t / DUR)                       # one octave over the clip
        else:
            fi = np.full(n, float(f))
        ph = 2 * np.pi * np.cumsum(fi) / FS + rng.uniform(0, 6.28)
        tones.append(_amp(noise, f) * np.sin(ph))
        inst.append(fi)
    return noise, tones, inst


def _st(x):
    return np.stack([x, x], 1)


def run(x, cfg, prm, nc, L=None):
    """Control pass over mono x -> (control dict, frame gains)."""
    L = analyse(_st(x), cfg) if L is None else L
    c = control_variant(L, cfg, prm, nc)
    return c, frame_gains_db(c['r'], c['notches'], len(x), cfg, nc)


def _through(sig, G, cfg):
    y = apply_gains(_st(sig), G, cfg)[:, 0]
    return np.concatenate([y[cfg.lat_p:], np.zeros(cfg.lat_p)])


def _band_cut(x, y, f):
    """Cut in dB of the power within +-1/24 oct of f."""
    fr = np.fft.rfftfreq(len(x), 1 / FS)
    m = np.abs(np.log2(np.maximum(fr, 1e-3) / f)) <= 1 / 24
    w = np.hanning(len(x))
    return float(10 * np.log10(np.sum(np.abs(np.fft.rfft(x * w)[m]) ** 2) / np.sum(np.abs(np.fft.rfft(y * w)[m]) ** 2)))


def measure_tones(kind, freqs, prm, nc, cfg=None, L=None, sc=None):
    """Mean per tone: tone cut, noise cut one band beside, excess reduction, nominal slot depth, freq error, coverage."""
    cfg = cfg or Cfg()
    noise, tones, inst = sc or scene(kind, freqs)
    x = noise + sum(tones)
    c, G = run(x, cfg, prm, nc, L)
    yn = _through(noise, G, cfg)
    idx, dep = c['notches']
    ticks = np.arange(KEEP.start // cfg.K, KEEP.stop // cfg.K)
    out = dict(cut=[], side=[], nominal=[], cents=[], cover=[])
    for tone, fi, f in zip(tones, inst, freqs):
        yt = _through(tone, G, cfg)
        out['cut'].append(tone_cut_db(tone[KEEP], yt[KEEP]))
        sides = [f * 2 ** (s / 6) for s in (-1, 1)] if kind == 'steady' else []
        if sides:
            out['side'].append(np.mean([_band_cut(noise[KEEP], yn[KEEP], s) for s in sides]))
        ft = fi[np.minimum((ticks + 1) * cfg.K - 1, len(fi) - 1)]
        sf = band_freq(idx[ticks], cfg)
        err = np.where(dep[ticks] > 0, 1200 * np.log2(sf / ft[:, None]), 1e9)
        best = np.argmin(np.abs(err), axis=1)
        e = err[np.arange(len(ticks)), best]
        hit = np.abs(e) < 200
        out['cover'].append(hit.mean())
        out['cents'].append(np.median(np.abs(e[hit])) if hit.any() else np.nan)
        out['nominal'].append(np.mean(np.where(hit, dep[ticks, best], 0.0)))
    r = {k: (float(np.mean(v)) if v else float('nan')) for k, v in out.items()}
    r['excess'] = r['cut'] - r['side']
    return r


def drums(dur=DUR):
    """Kick (pitch drop), snare (noise + 190 Hz) and hats (high-passed noise) at 120 bpm."""
    n = int(dur * FS)
    rng = np.random.default_rng(4)
    x = np.zeros(n)
    t = np.arange(int(0.3 * FS)) / FS
    kick = np.sin(2 * np.pi * np.cumsum(50 + 100 * np.exp(-t / 0.03)) / FS) * np.exp(-t / 0.06)
    snare = 0.5 * rng.standard_normal(len(t)) * np.exp(-t / 0.05) + 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.08)
    hat = 0.3 * np.diff(rng.standard_normal(len(t) + 1)) * np.exp(-t / 0.02)
    step = int(0.25 * FS)
    for i in range(int(np.ceil(n / step))):
        s = i * step
        hit = hat + (kick if i % 4 == 0 else 0) + (snare if i % 4 == 2 else 0)
        x[s:s + len(t)] += hit[:n - s]
    return 0.8 * x / np.max(np.abs(x))


def plain_signals():
    """Material without resonances to tame (saw chord and vocal have real harmonics: their cut is the price)."""
    return dict(pink=_noise(int(DUR * FS), 21), saw=saw_pad(DUR)[:, 0] * 0.4, vocal=vocal(DUR)[:, 0] * 0.4,
                drums=drums())


def false_cut(x, prm, nc, cfg=None, L=None):
    """Energy removed from x in dB."""
    cfg = cfg or Cfg()
    _, G = run(x, cfg, prm, nc, L)
    return tone_cut_db(x[KEEP], _through(x, G, cfg)[KEEP])


# ---------------------------------------------------------------- study runs

SEP = {k: list(np.round(330.0 * 2 ** (0.5 * np.arange(k)) / 7.0) * 7.0 + 3.0) for k in (4, 6, 8)}
CASES = ([(f'sep{k}', 'steady', v) for k, v in SEP.items()]
         + [(f'lone{f}', 'steady', [f]) for f in (80, 300, 1000, 5000, 12000)]
         + [('vib1k', 'vib', [1000.0]), ('glide500', 'glide', [500.0])])
_CACHE = {}


def cached_scene(name, kind, freqs):
    """Scene plus its band levels, built once."""
    if name not in _CACHE:
        sc = scene(kind, freqs)
        _CACHE[name] = (sc, analyse(_st(sc[0] + sum(sc[1])), Cfg()))
    return _CACHE[name]


def cached_plain():
    if 'plain' not in _CACHE:
        _CACHE['plain'] = {k: (v, analyse(_st(v), Cfg())) for k, v in plain_signals().items()}
    return _CACHE['plain']


def tone_table(smooth, nc, prm_kw=None, cases=CASES):
    prm = Params(smooth=smooth, notches=True, **(prm_kw or {}))
    rows = {}
    for name, kind, freqs in cases:
        sc, L = cached_scene(name, kind, freqs)
        rows[name] = measure_tones(kind, freqs, prm, nc, L=L, sc=sc)
    return rows


def plain_table(smooth, nc, prm_kw=None):
    prm = Params(smooth=smooth, notches=True, **(prm_kw or {}))
    return {k: false_cut(x, prm, nc, L=L) for k, (x, L) in cached_plain().items()}


def print_base(nc=NotchCfg()):
    for s in (0.5, 1.0):
        print(f'Smooth {s:g}: case cut side excess nominal cents cover')
        for k, r in tone_table(s, nc).items():
            print(f"  {k:9s} {r['cut']:5.2f} {r['side']:5.2f} {r['excess']:5.2f} {r['nominal']:5.2f} {r['cents']:5.1f} {r['cover']:4.2f}")
        print('  plain', {k: round(v, 2) for k, v in plain_table(s, nc).items()})


def budget(name, smooth=0.5, nc=NotchCfg()):
    """Mean over tones and kept ticks of each control stage at the tone's strongest band, then the measured cut."""
    cfg = Cfg()
    _, kind, freqs = [c for c in CASES if c[0] == name][0]
    sc, L = cached_scene(name, kind, freqs)
    prm = Params(smooth=smooth, notches=True)
    c = control_variant(L, cfg, prm, nc)
    ticks = np.arange(KEEP.start // cfg.K, KEEP.stop // cfg.K)
    fc = band_centres(cfg)
    S0 = reference_curve(L, cfg, prm.spread, 0.0)
    w = node_weights(prm.nodes, fc)
    rows = []
    for f in freqs:
        near = np.nonzero(np.abs(np.log2(fc / f)) < 1 / 6)[0]
        i = near[np.argmax(L[ticks][:, near].mean(0))]
        wf = half_width_hz(fc[i], cfg, nc)
        gd = 10 * np.log10(max(fc[i] * (2 ** (1 / 12) - 2 ** (-1 / 12)) / wf, 1))
        idx, dep = c['notches']
        sf = band_freq(idx[ticks], cfg)
        hit = (np.abs(np.log2(sf / f)) < 1 / 6) & (dep[ticks] > 0)
        rows.append(dict(e_mean=(L - S0)[ticks, i].mean(), e_focus=c['e'][ticks, i].mean(), gain=gd, w=w[i],
                         sharp=c['sh'][ticks, i].mean(), band_part=c['r'][ticks, i].mean(),
                         rn_ar=c['rnn'][ticks, i].mean(), slot=np.where(hit, dep[ticks], 0).max(1).mean()))
    m = {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}
    k0, k1, k2 = [float(knee(v, cfg.thr_db)) for v in (m['e_mean'], m['e_focus'], m['e_focus'] + m['gain'])]
    meas = tone_table(smooth, nc, cases=[(name, kind, freqs)])[name]
    print(name, 'smooth', smooth, {k: round(v, 2) for k, v in m.items()})
    print(f"  chain dB: target S*(12-1.5)={smooth * 10.5:.2f} | S*k(e_mean)={smooth * k0:.2f} | +focus={smooth * k1:.2f} |"
          f" +widthgain={smooth * k2:.2f} | *w*sharp(A/R)={m['rn_ar']:.2f} | slot={m['slot']:.2f} |"
          f" measured tone cut={meas['cut']:.2f} (band part {m['band_part']:.2f})")
    fn = np.mean(freqs)
    print(f"  shape: nominal {m['slot']:.1f} dB -> effective {effective_cut_db(m['slot'], freqs[0], cfg, nc):.2f} on-tone")


C = before
CANDIDATES = {
    'before': C(),
    'A sharp 1.0+5': C(sharp_lo=1.0),
    'A sharp 0.5+4': C(sharp_lo=0.5, sharp_span=4.0),
    'A2 flank mean': C(prom='mean'),
    'B notch focus 0': C(focus_fac=0.0),
    'B2 offset +3': C(offset_db=3.0),
    'C flat 2.5bin': C(min_bins=2.5, flat=0.5, gain_min_bins=1.5),
    'C2 flat 3bin': C(min_bins=3.0, flat=0.5, gain_min_bins=1.5),
    'D mul 1.45': C(depth_mul=1.45),
    'E drive^0.6': C(drive_exp=0.6),
}
_A = dict(sharp_lo=1.0)
COMBOS = {
    'F prom+0': C(prom_excess=0.0),
    'F prom+3': C(prom_excess=3.0),
    'cons D+E.75': C(depth_mul=1.4, drive_exp=0.75),
    'cons +A': C(depth_mul=1.4, drive_exp=0.75, **_A),
    'rec A D E B2': C(depth_mul=1.45, drive_exp=0.7, offset_db=2.0, **_A),
    'rec +flat2.2': C(depth_mul=1.3, drive_exp=0.7, offset_db=2.0, min_bins=2.0, flat=0.4, gain_min_bins=1.5, **_A),
    'rec +F': C(depth_mul=1.45, drive_exp=0.7, prom_excess=0.0, **_A),
    'strong': C(depth_mul=1.6, drive_exp=0.6, offset_db=4.0, **_A),
    'strong flat': C(depth_mul=1.4, drive_exp=0.6, offset_db=4.0, min_bins=2.5, flat=0.5, gain_min_bins=1.5, **_A),
}


def summary(nc, smooth, prm_kw=None):
    """One row: tone cuts, collateral beside, plain-signal losses."""
    t = tone_table(smooth, nc, prm_kw)
    p = plain_table(smooth, nc, prm_kw)
    lone = ['lone300', 'lone1000', 'lone5000', 'lone12000']
    avg = lambda names, k: float(np.mean([t[n][k] for n in names]))
    return dict(sep4=t['sep4']['cut'], sep6=t['sep6']['cut'], sep8=t['sep8']['cut'], lone=avg(lone, 'cut'),
                l80=t['lone80']['cut'], vib=t['vib1k']['cut'], glide=t['glide500']['cut'],
                sidesep=avg(['sep4', 'sep6', 'sep8'], 'side'), side300=t['lone300']['side'], side1k=t['lone1000']['side'],
                side5k=t['lone5000']['side'], pink=p['pink'], saw=p['saw'], vocal=p['vocal'], drums=p['drums'])


_R = dict(sharp_lo=1.0, depth_mul=1.5, mul_fade=True)
FINAL = {
    'before': C(),
    'conservative': C(drive_exp=0.75, **_R),
    'recommended': NotchCfg(),
    'strong': C(drive_exp=0.6, offset_db=4.0, **_R),
}


BEFORE_EDITS = [   # (file under gen/lib, current text, earlier text); applied to a temporary copy of gen/
    ('notch.genexpr', '(nhP - 1.0) / 5', '(nhP - 2.5) / 5'),
    ('control.genexpr', 'kneeDb(ctE + ctGn + 2, thrDb)', 'kneeDb(ctE + ctGn, thrDb)'),
    ('control.genexpr', 'clamp(ctDrv * ctW * ctKn', 'clamp(smoothAmt * ctW * ctKn'),
    ('notch_shape.genexpr', 'nsV = peek(notchBuf, k) + nsDc * 0.5', 'nsV = peek(notchBuf, k) + nsD * 0.5'),
]


def gen_check(freqs=None):
    """Real gen~ core + the pfft~ model on the six-tone scene: gen/ and a copy with the earlier constants, vs the prototype."""
    import shutil
    import tempfile
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    for p in ('test/live', 'test/gen', 'tools'):
        sys.path.insert(0, str(root / p))
    import smothe_predict as sp
    from genexpr_run import GenProgram
    freqs = freqs or SEP[6]
    noise, tones, _ = scene('steady', freqs)
    x = noise + sum(tones)
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(root / 'gen', Path(tmp) / 'gen')
        for name, new, old in BEFORE_EDITS:
            f = Path(tmp) / 'gen' / 'lib' / name
            text = f.read_text()
            assert text.count(new) == 1, (name, new)
            f.write_text(text.replace(new, old))
        for label, base, nc in (('before', Path(tmp), before()), ('now', root, NotchCfg())):
            sp.make = lambda fs, base=base: GenProgram.from_file('gen/main.genexpr', root=base, samplerate=fs)
            gains, notch, lo, fr = sp.run_core(x, int(FS))
            _, G = run(x, Cfg(), Params(notches=True), nc)
            for src in ('gen', 'proto'):
                cuts = [tone_cut_db(t[KEEP], (_gen_apply(sp, t, gains, notch, lo, fr) if src == 'gen'
                                             else _through(t, G, Cfg()))[KEEP]) for t in tones]
                print(label, src, 'mean cut', round(float(np.mean(cuts)), 2), [round(c, 2) for c in cuts])


def _gen_apply(sp, sig, gains, notch, lo, fr):
    """sp.apply_model for a signal other than the one the gains came from (superposition)."""
    return sp.apply_model(sig, gains, notch, lo, fr)[0]


def print_rows(rows, smooth, prm_kw=None):
    head = None
    for name, nc in rows.items():
        r = summary(nc, smooth, prm_kw)
        if head is None:
            head = list(r)
            print(f'Smooth {smooth:g}'.ljust(16), ' '.join(f'{h:>6s}' for h in head))
        print(name.ljust(16), ' '.join(f'{r[h]:6.2f}' for h in head), flush=True)


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'base'
    if mode == 'base':
        print_base()
    elif mode == 'cand':
        print_rows(CANDIDATES, 0.5)
        print_rows(CANDIDATES, 1.0)
    elif mode == 'detail':
        for n in ('before', 'cons +A', 'rec A D E B2', 'strong'):
            for s_ in (0.5, 1.0):
                t = tone_table(s_, {'before': C(), **COMBOS}[n])
                print(n, s_, {k: (round(v['cut'], 1), round(v['nominal'], 1)) for k, v in t.items()})
    elif mode == 'final':
        print_rows(FINAL, 0.5)
        print_rows(FINAL, 1.0)
        for s_ in (0.5, 1.0):
            for n, nc in FINAL.items():
                t = tone_table(s_, nc)
                print(n, s_, {k: (round(v['cut'], 1), round(v['side'], 1), round(v['nominal'], 1)) for k, v in t.items()})
    elif mode == 'gen':
        gen_check()
    elif mode == 'combo':
        print_rows({'before': C(), **COMBOS}, 0.5)
        print_rows({'before': C(), **COMBOS}, 1.0)
    elif mode == 'budget':
        for n in ('sep6', 'lone1000', 'lone300'):
            for s in (0.5, 1.0):
                budget(n, s)
        for f in (20.3, 42.7, 213.3, 512.5):
            print('bin', f, {d: round(effective_cut_db(d, f * FS / 2048, Cfg(), NotchCfg()), 2) for d in (3, 6, 12, 24)})
