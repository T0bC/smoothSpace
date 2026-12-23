"""smotheSpace DSP prototype: band-domain control math + analysis + both apply paths (Python reference for gen~ / JS).

Everything here is the spec the device must reproduce; the decided constants live in Cfg / Params defaults.
Units: levels in dB (mean-square of the band-pass output, dB re 1.0), reductions r in dB (positive = cut).
"""
from dataclasses import dataclass, field

import numpy as np

LN2 = np.log(2.0)


@dataclass
class Cfg:
    fs: float = 48000.0
    B: int = 60                 # log bands 20 Hz..20 kHz
    K: int = 32                 # control interval in samples
    f_lo: float = 20.0
    f_hi: float = 20000.0
    q_fac: float = 1.0          # analysis band-pass -3 dB width in band spacings
    tau_min_ms: float = 5.0     # envelope time constant = max(tau_min, tau_cyc / f)
    tau_cyc: float = 3.0
    excl: int = 1               # centre zone half-width (bands) excluded from the reference
    top_p: float = 0.8          # 1/dB sharpness of the soft peak-top reference
    thr_db: float = 1.5         # knee: no cut at e <= 0, full slope (e - thr) from 2 thr
    space_lo_db: float = -70.0  # Space f(): smoothstep of the sidechain band level over lo .. lo + span
    space_span_db: float = 30.0
    present_lo_db: float = -85.0  # ... times a ramp on the main band level (nothing to cut where the main is silent)
    present_span_db: float = 15.0
    detector: str = 'mid'
    N: int = 2048
    hop: int = 512
    lat_p: int = 1984
    la_ms: float = 5.0          # look-ahead of the Precise gain (ms, capped at N/2 - 64 samples)
    bell_bw_fac: float = 2.0    # Zero Latency bell bandwidth in band spacings
    bell_c: float = 0.0         # bell gain scale (0 = derive from the cascade overlap)
    notch_count: int = 6
    notch_half_oct: float = 1 / 20
    notch_min_bins: float = 1.5
    notch_drive_exp: float = 0.7   # notch drive = Smooth ** exp (Smooth <= 0: no notch)
    notch_offset_db: float = 2.0   # added to the notch excess
    notch_comp: float = 0.5        # depth x (1 + comp * (min_bins / half width in bins) ** 2): window loss of narrow notches

    @property
    def oct_per_band(self):
        return np.log2(self.f_hi / self.f_lo) / self.B


@dataclass
class Node:
    on: bool = True
    kind: str = 'bell'          # 'low' | 'bell' | 'high'
    freq: float = 1000.0
    amount: float = 0.0         # -1..+1
    width: float = 1.0          # octaves


@dataclass
class Params:
    smooth: float = 0.5         # -1..+1, below 0 = boost
    spread: float = 1.0
    focus: float = 0.5
    attack_ms: float = 5.0
    release_ms: float = 120.0
    space: float = 0.0
    space_attack_ms: float = 10.0
    space_release_ms: float = 100.0
    max_cut: float = 12.0
    max_boost: float = 6.0
    range_lo: float = 20.0
    range_hi: float = 20000.0
    mix: float = 1.0
    nodes: list = field(default_factory=lambda: [Node(True, 'low', 60.0, -1.0, 1.0),
                                                 Node(True, 'high', 16000.0, -1.0, 1.0)])
    notches: bool = False


def band_centres(cfg):
    i = np.arange(cfg.B)
    return cfg.f_lo * (cfg.f_hi / cfg.f_lo) ** ((i + 0.5) / cfg.B)


def band_index(f, cfg):
    """Fractional band index of frequency f (centre of band i = i), unclamped."""
    return np.log(np.asarray(f, float) / cfg.f_lo) / np.log(cfg.f_hi / cfg.f_lo) * cfg.B - 0.5


def node_weights(nodes, f):
    """w(f) = clamp(1 + sum amount * shape, 0, 2); bell = Gaussian (sigma = width / 2 oct), shelves = smoothstep over width."""
    f = np.asarray(f, float)
    acc = np.zeros_like(f)
    for n in nodes:
        if not n.on:
            continue
        d = np.log2(f / n.freq)
        if n.kind == 'bell':
            shape = np.exp(-0.5 * (d / (n.width / 2.0)) ** 2)
        else:
            t = np.clip(d / n.width + 0.5, 0.0, 1.0)
            s = t * t * (3 - 2 * t)
            shape = 1 - s if n.kind == 'low' else s
        acc += n.amount * shape
    return np.clip(1.0 + acc, 0.0, 2.0)


def knee(e, thr):
    """Soft threshold: 0 for e <= 0, quadratic to 2 thr, then e - thr."""
    e = np.asarray(e, float)
    k = 2.0 * thr
    return np.where(e <= 0, 0.0, np.where(e >= k, e - thr, e * e / (2.0 * max(k, 1e-12))))


def smoothing_matrix(cfg, spread_oct, excl=None):
    """Row i = Gaussian weights over bands (sigma = Spread / 2 oct), |i-j| <= excl set to 0, rows sum to 1."""
    excl = cfg.excl if excl is None else excl
    idx = np.arange(cfg.B)
    d = (idx[:, None] - idx[None, :])
    sigma = max(spread_oct, 1e-3) / 2.0
    M = np.exp(-0.5 * (np.abs(d) * cfg.oct_per_band / sigma) ** 2)
    M[np.abs(d) <= excl] = 0.0
    s = M.sum(axis=1, keepdims=True)
    return np.where(s > 1e-12, M / np.maximum(s, 1e-300), 0.0)


def reference_curve(L, cfg, spread, focus):
    """S = mean-in-dB reference (focus 0) blended linearly to a soft peak-top reference (focus 1)."""
    L = np.asarray(L, float)
    M = smoothing_matrix(cfg, spread)
    has = M.sum(axis=1) > 0.5
    mean = L @ M.T
    top = _soft_top(L, M, cfg.top_p)
    S = mean + focus * (top - mean)
    return np.where(has, S, L)


def _soft_top(L, M, p):
    m = L.max(axis=-1, keepdims=True)
    e = np.exp(p * (L - m)) @ M.T
    return np.log(np.maximum(e, 1e-300)) / p + m


def ar_filter(r, att_ms, rel_ms, K, fs):
    """One-pole attack / release on dB values per control tick; attack while |target| > |state|."""
    r = np.asarray(r, float)
    aa = 1 - np.exp(-K / (fs * att_ms * 1e-3))
    ar = 1 - np.exp(-K / (fs * rel_ms * 1e-3))
    out = np.empty_like(r)
    s = np.zeros(r.shape[1:])
    for t in range(r.shape[0]):
        c = np.where(np.abs(r[t]) > np.abs(s), aa, ar)
        s = s + c * (r[t] - s)
        out[t] = s
    return out


def space_f(Lsc, L, cfg=None):
    """Space activity 0..1: smoothstep of the absolute sidechain band level, times a presence ramp on the main band level."""
    cfg = cfg or Cfg()
    t = np.clip((np.asarray(Lsc, float) - cfg.space_lo_db) / cfg.space_span_db, 0, 1)
    present = np.clip((np.asarray(L, float) - cfg.present_lo_db) / cfg.present_span_db, 0, 1)
    return t * t * (3 - 2 * t) * present


def peaking_coeffs(f0, gain_db, bw_oct, fs):
    """RBJ peaking EQ (bandwidth form), a0 normalised. Returns b, a of shape (..., 3); gain 0 -> b == a exactly."""
    f0 = np.asarray(f0, float); g = np.asarray(gain_db, float); bw = np.asarray(bw_oct, float)
    A = 10 ** (g / 40.0)
    w0 = 2 * np.pi * f0 / fs
    alpha = np.sin(w0) * np.sinh(LN2 / 2 * bw * w0 / np.sin(w0))
    c = np.cos(w0)
    a0 = 1 + alpha / A
    b = np.stack([(1 + alpha * A) / a0, -2 * c / a0, (1 - alpha * A) / a0], axis=-1)
    a = np.stack([np.ones_like(a0), -2 * c / a0, (1 - alpha / A) / a0], axis=-1)
    return b, a


# ---------------------------------------------------------------- analysis

def _bank_sos(cfg):
    """RBJ constant-0-dB band-pass per band, bandwidth q_fac band spacings; returns (B, 3) b and a arrays."""
    fc = band_centres(cfg)
    bw = cfg.q_fac * cfg.oct_per_band
    Q = 1.0 / (2.0 * np.sinh(LN2 / 2.0 * bw))
    w0 = 2 * np.pi * fc / cfg.fs
    al = np.sin(w0) / (2 * Q)
    a0 = 1 + al
    b = np.stack([al / a0, np.zeros_like(al), -al / a0], axis=-1)
    a = np.stack([np.ones_like(al), -2 * np.cos(w0) / a0, (1 - al) / a0], axis=-1)
    return b, a


def env_coeffs(cfg):
    """One-pole coefficient of the mean-square envelope per band: tau = max(tau_min, tau_cyc / f)."""
    fc = band_centres(cfg)
    tau = np.maximum(cfg.tau_min_ms * 1e-3, cfg.tau_cyc / fc)
    return 1.0 - np.exp(-1.0 / (cfg.fs * tau))


def analysis_bank(x, cfg, linear=False):
    """Mono x -> envelope per control tick, shape (n // K, B): dB of band mean-square (or linear if linear)."""
    from scipy.signal import lfilter
    b, a = _bank_sos(cfg)
    ec = env_coeffs(cfg)
    T = len(x) // cfg.K
    out = np.empty((T, cfg.B))
    idx = np.arange(1, T + 1) * cfg.K - 1
    for i in range(cfg.B):
        y = lfilter(b[i], a[i], x)
        e = lfilter([ec[i]], [1.0, ec[i] - 1.0], y * y)
        out[:, i] = e[idx]
    return out if linear else _db(out)


def _db(e):
    return 10.0 * np.log10(np.maximum(e, 1e-12))


def detector_input(x2, mode):
    """Stereo (n, 2) -> mono detector signal for the one-bank modes."""
    if mode == 'mid':
        return 0.5 * (x2[:, 0] + x2[:, 1])
    if mode == 'smax':
        return np.where(np.abs(x2[:, 0]) >= np.abs(x2[:, 1]), x2[:, 0], x2[:, 1])
    raise ValueError(mode)


def analyse(x2, cfg, detector=None):
    """Stereo (n, 2) -> L (T, B) dB with the configured detector ('mid', 'smax' = one bank; 'lvlmax', 'power' = two banks)."""
    mode = detector or cfg.detector
    if mode in ('mid', 'smax'):
        return analysis_bank(detector_input(x2, mode), cfg)
    el = analysis_bank(x2[:, 0], cfg, linear=True)
    er = analysis_bank(x2[:, 1], cfg, linear=True)
    if mode == 'lvlmax':
        return _db(np.maximum(el, er))
    if mode == 'power':
        return _db(0.5 * (el + er))
    raise ValueError(mode)


# ---------------------------------------------------------------- control chain

def range_mask(cfg, lo, hi):
    fc = band_centres(cfg)
    return (fc >= lo) & (fc <= hi)


def reductions(L, Lsc, cfg, prm):
    """Open-loop reductions per tick and band (before A/R): S, w, e, r_smooth, r_space (dB, positive = cut)."""
    L = np.asarray(L, float)
    S = reference_curve(L, cfg, prm.spread, prm.focus)
    w = node_weights(prm.nodes, band_centres(cfg))
    e = L - S
    r_smooth = np.clip(prm.smooth * w * knee(e, cfg.thr_db), -prm.max_boost, prm.max_cut)
    r_space = prm.space * prm.max_cut * space_f(Lsc, L, cfg)
    return dict(S=S, w=w, e=e, r_smooth=r_smooth, r_space=r_space)


def combine(r_smooth, r_space, prm):
    return np.clip(r_smooth + r_space, -prm.max_boost, prm.max_cut) * prm.mix


def control_run(L, Lsc, cfg, prm):
    """Whole control chain over ticks: reductions -> separate A/R per path -> sum, clamp, Mix -> range mask.
    With prm.notches the cut of narrow peaks is moved from the bands into notch slots (key 'notches': idx, depth)."""
    red = reductions(L, Lsc, cfg, prm)
    mask = range_mask(cfg, prm.range_lo, prm.range_hi)
    r_s = red['r_smooth']
    out = {}
    if prm.notches:
        Lf = _one_pole_time(np.asarray(L, float), 0.05, cfg)
        sh = sharpness(Lf)
        fcb = band_centres(cfg)
        band_hz = fcb * (2 ** (cfg.oct_per_band / 2) - 2 ** (-cfg.oct_per_band / 2))
        wf = np.maximum(fcb * (2 ** cfg.notch_half_oct - 1), cfg.notch_min_bins * cfg.fs / cfg.N)
        gain_db = 10 * np.log10(np.maximum(band_hz / wf, 1.0))                       # a tone fills one notch width, not the band
        drive = prm.smooth ** cfg.notch_drive_exp if prm.smooth > 0 else 0.0
        rn_full = np.clip(drive * red['w'] * knee(red['e'] + gain_db + cfg.notch_offset_db, cfg.thr_db), 0.0, prm.max_cut)
        rn = np.where(r_s > 0, rn_full * sh, 0.0)
        r_s = r_s * (1.0 - sh)
        rnn = ar_filter(rn, prm.attack_ms, prm.release_ms, cfg.K, cfg.fs) * mask
        idx, depth = pick_notches(rnn, Lf, cfg)
        idx, depth = track_slots(idx, np.minimum(depth, prm.max_cut) * prm.mix)
        out['notches'] = (idx, depth)
    rs = ar_filter(r_s, prm.attack_ms, prm.release_ms, cfg.K, cfg.fs)
    rp = ar_filter(red['r_space'], prm.space_attack_ms, prm.space_release_ms, cfg.K, cfg.fs)
    r = combine(rs, rp, prm) * mask
    return dict(red, rs=rs, rp=rp, r=r, **out)


def _one_pole_time(x, tau_s, cfg):
    from scipy.signal import lfilter
    a = 1 - np.exp(-cfg.K / (cfg.fs * tau_s))
    return lfilter([a], [1, a - 1], x, axis=0, zi=(1 - a) * x[:1] * np.ones((1, x.shape[1])))[0]


# ---------------------------------------------------------------- bins, notches

def band_freq(idx, cfg):
    return cfg.f_lo * (cfg.f_hi / cfg.f_lo) ** ((np.asarray(idx, float) + 0.5) / cfg.B)


def bin_map(cfg):
    """Fractional band index of every rfft bin (N/2 + 1), clamped to [0, B-1]."""
    f = np.arange(cfg.N // 2 + 1) * cfg.fs / cfg.N
    return np.clip(band_index(np.maximum(f, 1e-3), cfg), 0, cfg.B - 1)


def bin_gains_db(r, cfg):
    """Band reductions (F, B) dB -> per-bin reductions (F, N/2 + 1), linear in dB across the fractional band index."""
    u = bin_map(cfg)
    lo = np.minimum(np.floor(u).astype(int), cfg.B - 2)
    fr = u - lo
    r = np.asarray(r, float)
    return r[:, lo] * (1 - fr) + r[:, lo + 1] * fr


def notch_shape_db(f, fn, depth, cfg):
    """Hann-shaped cut (dB, positive) around fn: half width max(half_oct, min_bins bins) in Hz; the depth is raised for
    narrow notches, which the STFT window would otherwise flatten."""
    df = cfg.fs / cfg.N
    wf = max(fn * (2 ** cfg.notch_half_oct - 1), cfg.notch_min_bins * df)
    x = np.abs(np.asarray(f, float) - fn) / wf
    depth = depth * (1 + cfg.notch_comp * (cfg.notch_min_bins * df / wf) ** 2)
    return np.where(x < 1.0, depth * 0.5 * (1 + np.cos(np.pi * np.minimum(x, 1.0))), 0.0)


def sharpness(L):
    """0..1 'is a narrow peak': level over the higher of the bands two steps away, smoothstep over 1..6 dB."""
    L = np.asarray(L, float)
    P = np.zeros_like(L)
    P[..., 2:-2] = L[..., 2:-2] - np.maximum(L[..., :-4], L[..., 4:])
    t = np.clip((P - 1.0) / 5.0, 0, 1)
    s = t * t * (3 - 2 * t)
    s[..., :2] = 0.0; s[..., -2:] = 0.0
    return s


def pick_notches(rn, L, cfg, count=None):
    """Per tick: the `count` strongest local maxima of rn (+-2 bands) -> (fractional band idx, depth dB), (T, count)."""
    count = cfg.notch_count if count is None else count
    rn = np.asarray(rn, float); L = np.asarray(L, float)
    T, B = rn.shape
    pad = np.pad(rn, ((0, 0), (2, 2)), constant_values=-1.0)
    left = np.maximum(pad[:, 0:B], pad[:, 1:B + 1])
    right = np.maximum(pad[:, 3:B + 3], pad[:, 4:B + 4])
    is_max = (rn > 0) & (rn > left) & (rn >= right)
    cand = np.where(is_max, rn, 0.0)
    order = np.argsort(-cand, axis=1, kind='stable')[:, :count]
    depth = np.take_along_axis(cand, order, axis=1)
    i = order
    Lp = np.pad(L, ((0, 0), (1, 1)), mode='edge')
    a = np.take_along_axis(Lp, i, 1); b = np.take_along_axis(Lp, i + 1, 1); c = np.take_along_axis(Lp, i + 2, 1)
    den = a - 2 * b + c
    delta = np.where(den < -1e-9, 0.5 * (a - c) / np.where(den < -1e-9, den, -1.0), 0.0)
    idx = np.where(depth > 0, i + np.clip(delta, -0.5, 0.5), 0.0)
    return idx, depth


def track_slots(idx, depth, max_jump=1.5):
    """Keep each notch in the same slot over time (needed for filter state in Zero Latency)."""
    T, N = idx.shape
    oi = np.zeros((T, N)); od = np.zeros((T, N))
    for t in range(T):
        if t == 0:
            oi[0], od[0] = idx[0], depth[0]
            continue
        oi[t], od[t] = oi[t - 1], 0.0
        items = [(idx[t, j], depth[t, j]) for j in range(N) if depth[t, j] > 0]
        used = [False] * len(items)
        assigned = [False] * N
        for s in range(N):
            if od[t - 1, s] <= 0 or not items:
                continue
            best, bd = -1, max_jump
            for q, (qi, _) in enumerate(items):
                d = abs(qi - oi[t - 1, s])
                if not used[q] and d <= bd:
                    best, bd = q, d
            if best >= 0:
                used[best] = True; assigned[s] = True
                oi[t, s], od[t, s] = items[best]
        free = [s for s in range(N) if not assigned[s]]
        for q, (qi, qd) in enumerate(items):
            if not used[q] and free:
                s = free.pop(0)
                oi[t, s], od[t, s] = qi, qd
    return oi, od


# ---------------------------------------------------------------- apply: Zero Latency

def bell_bw(cfg):
    return cfg.bell_bw_fac * cfg.oct_per_band


def bell_scale(cfg):
    """DC gain of the deconvolution (a uniform cut r needs bell gains -c r); = sum of bell_taps, ~ 1 / (summed bell overlap)."""
    if cfg.bell_c > 0:
        return cfg.bell_c
    return float(_bell_taps_raw(cfg).sum())


def bell_kernel(cfg, half=10):
    """Cut (dB at a mid band centre) per dB of bell gain, for bells `half` bands either side (shift-invariant in log f)."""
    from scipy.signal import freqz
    fc = band_centres(cfg)
    i0 = cfg.B // 2
    return np.array([-20 * np.log10(abs(freqz(*peaking_coeffs(fc[i0 + j], -1.0, bell_bw(cfg), cfg.fs), worN=[fc[i0]], fs=cfg.fs)[1][0]))
                     for j in range(-half, half + 1)])


def _bell_taps_raw(cfg, half_taps=6):
    from scipy.linalg import toeplitz
    m = bell_kernel(cfg)
    half = len(m) // 2
    col = np.zeros(4 * half + 1); col[:half + 1] = m[half:]
    return np.linalg.inv(toeplitz(col))[2 * half, 2 * half - half_taps:2 * half + half_taps + 1]


def bell_taps(cfg, half_taps=6):
    """FIR over bands that inverts the bell overlap (centre row of the inverse Toeplitz of the bell kernel)."""
    return _bell_taps_raw(cfg, half_taps)


def bell_gains(r, cfg):
    """Band reductions (T, B) dB -> bell gains (T, B) dB (negative = cut) = -(taps over bands of r), edges replicated."""
    r = np.asarray(r, float)
    h = bell_taps(cfg)
    k = len(h) // 2
    pad = np.pad(r, ((0, 0), (k, k)), mode='edge')
    out = np.zeros_like(r)
    for j, hj in enumerate(h):
        out += hj * pad[:, j:j + r.shape[1]]
    return -out


def _notch_bw(f, cfg):
    df = cfg.fs / cfg.N
    wf = np.maximum(f * (2 ** cfg.notch_half_oct - 1), cfg.notch_min_bins * df)
    return np.log2((f + wf / 2) / np.maximum(f - wf / 2, 1.0))


def apply_zero(x2, r, cfg, notches=None):
    """Series RBJ bells at the band centres, gain -c * r_i; tick m (computed at the end of block m) acts from block m + 1."""
    from scipy.signal import lfilter
    x2 = np.asarray(x2, float)
    n = len(x2); K = cfg.K
    T = r.shape[0]
    fc = band_centres(cfg)
    gain = bell_gains(r, cfg)
    bb, ba = peaking_coeffs(fc[None, :], gain, bell_bw(cfg), cfg.fs)               # (T, B, 3)
    nn = 0
    if notches is not None:
        nidx, ndep = notches
        nn = nidx.shape[1]
        nf = band_freq(nidx, cfg)
        nb, na = peaking_coeffs(nf, -ndep, _notch_bw(nf, cfg), cfg.fs)             # (T, N, 3)
    zb = np.zeros((cfg.B, 2, 2)); zn = np.zeros((max(nn, 1), 2, 2))
    y = x2.copy()
    for m in range((n + K - 1) // K):
        t = m - 1
        if t < 0 or t >= T:
            continue
        seg = y[m * K:(m + 1) * K]
        act = np.nonzero(np.abs(gain[t]) > 1e-4)[0]
        zb[np.setdiff1d(np.arange(cfg.B), act)] = 0.0
        for i in act:
            seg, zb[i] = lfilter(bb[t, i], ba[t, i], seg, axis=0, zi=zb[i])
        for j in range(nn):
            if ndep[t, j] > 1e-4:
                seg, zn[j] = lfilter(nb[t, j], na[t, j], seg, axis=0, zi=zn[j])
            else:
                zn[j] = 0.0
        y[m * K:(m + 1) * K] = seg
    return y


# ---------------------------------------------------------------- apply: Precise

def gain_delay(cfg, mode, la_samples):
    """Samples the core delays its gain stream relative to the moment pfft~ reads it (frame newest sample, N - 64).
    'centre': the frame's gain is the cut for the window centre plus look-ahead -> N/2 - 64 - LA.
    'lead': LAT_P - LA (the gain applied as if it were a time-domain gain of the delayed output)."""
    cap = cfg.N // 2 - 64
    la = min(int(la_samples), cap)
    return cfg.N // 2 - 64 - la if mode == 'centre' else cfg.lat_p - la


def apply_precise(x2, r, cfg, notches=None, delay_mode='centre', dtype=np.float64):
    """STFT (N, hop, periodic Hann analysis + synthesis), per-bin cut from band reductions, output = input delayed by lat_p."""
    import scipy.fft as sfft
    x2 = np.asarray(x2, float)
    n = len(x2); N, hop, K = cfg.N, cfg.hop, cfg.K
    w = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N))
    F = (n - 1 + N - hop) // hop + 1
    s = np.arange(F) * hop - (N - hop)                                              # frame start (input time)
    la = int(round(cfg.la_ms * 1e-3 * cfg.fs))
    D = gain_delay(cfg, delay_mode, la)
    tg = s + N - 64 - D
    m = np.floor((tg + 1) / K).astype(int) - 1
    T = r.shape[0]
    ok = (m >= 0)
    mm = np.clip(m, 0, T - 1)
    Gb = np.where(ok[:, None], np.asarray(r, float)[mm], 0.0)
    G = bin_gains_db(Gb, cfg)
    if notches is not None:
        nidx, ndep = notches
        fb = np.arange(N // 2 + 1) * cfg.fs / N
        for j in range(nidx.shape[1]):
            for f_i in np.nonzero(ok & (ndep[mm, j] > 0))[0]:
                G[f_i] += notch_shape_db(fb, float(band_freq(nidx[mm[f_i], j], cfg)), ndep[mm[f_i], j], cfg)
    g = 10.0 ** (-G / 20.0)
    out = np.zeros((n, 2))
    norm = np.zeros(F * hop + N)
    L = (F - 1) * hop + N
    for ch in range(2):
        xp = np.zeros(L)
        xp[N - hop:N - hop + n] = x2[:, ch]
        fr = np.lib.stride_tricks.sliding_window_view(xp, N)[::hop][:F]
        X = sfft.rfft((fr * w).astype(dtype), axis=-1)
        Y = X * g.astype(dtype)
        fo = sfft.irfft(Y, N, axis=-1).astype(float) * w
        acc = np.zeros(L)
        for k in range(F):
            acc[k * hop:k * hop + N] += fo[k]
        nat = acc[N - hop:N - hop + n]                                               # natural position = input time
        out[cfg.lat_p:, ch] = nat[:n - cfg.lat_p] / _ola_norm(w, hop)
    return out


def _ola_norm(w, hop):
    """Sum of squared windows overlapping one sample (1.5 for Hann, overlap 4)."""
    return float(np.sum(w ** 2) / hop)
