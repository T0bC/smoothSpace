"""Study: per-bin cut threshold from FFT data (reference on a 1/12 octave grid, cut per bin), Python model only.

Frames: N 2048, hop 512, periodic Hann; output = input delayed by 1984 samples like the device.
Levels: dB with a full-scale sine = 0 dB at its peak bin after the 1-2-1 detail smoothing.
"""
import numpy as np

from smothe_dsp import knee

FS, N, HOP, LAT = 48000.0, 2048, 512, 1984
DF = FS / N
G_PER_OCT, G = 12, 120


def window(n):
    """Periodic Hann."""
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)


def grid_hz():
    """Reference grid: 1/12 octave from 20 Hz, 10 octaves."""
    return 20.0 * 2 ** (np.arange(G) / G_PER_OCT)


def detail_power(p):
    """[1 2 1] / 4 smoothing of the bin powers (last axis, edges mirrored)."""
    q = np.concatenate([p[..., 1:2], p, p[..., -2:-1]], -1)
    return 0.25 * q[..., :-2] + 0.5 * q[..., 1:-1] + 0.25 * q[..., 2:]


def levels_db(p, n):
    """Bin powers of an n-point Hann frame -> detail levels, full-scale sine = 0 dB."""
    return 10 * np.log10(np.maximum(detail_power(p) / (0.625 * (n / 4) ** 2), 1e-12))


def env_grid(L, n=N, floor_db=40.0, half_oct=1 / 6, min_hz=60.0):
    """Peak envelope: per grid point the largest bin level within +-max(half_oct, min_hz); floored floor_db under the maximum."""
    df = FS / n
    E = np.empty(L.shape[:-1] + (G,))
    for g, f in enumerate(grid_hz()):
        h = max(f * (2 ** half_oct - 1), min_hz)
        lo = max(int(np.ceil((f - h) / df)), 0)
        hi = min(int(np.floor((f + h) / df)), L.shape[-1] - 1)
        E[..., g] = L[..., lo:hi + 1].max(-1)
    return np.maximum(E, E.max(-1, keepdims=True) - floor_db)


def _kernel(spread):
    """Row-normalised Gaussian over the grid, sigma = spread / 2 octaves (centre included)."""
    d = np.subtract.outer(np.arange(G), np.arange(G)) / G_PER_OCT
    K = np.exp(-0.5 * (d / (max(spread, 1e-3) / 2)) ** 2)
    return K / K.sum(1, keepdims=True)


def _mean_top(E, K, focus, p):
    """Gaussian mean in dB, blended by focus towards the soft maximum."""
    M = E @ K.T
    if focus <= 0:
        return M
    m = E.max(-1, keepdims=True)
    T = np.log(np.maximum(np.exp(p * (E - m)) @ K.T, 1e-300)) / p + m
    return M + focus * (T - M)


def reference(E, spread, focus, clip_db=3.0, top_p=0.8):
    """Threshold on the grid. With clip_db, peaks are first limited to clip_db over the plain mean (second pass)."""
    K = _kernel(spread)
    if clip_db is not None:
        E = np.minimum(E, E @ K.T + clip_db)
    return _mean_top(E, K, focus, top_p)


def to_bins(S, n=N):
    """Grid values -> bins, linear in log frequency."""
    f = np.arange(n // 2 + 1) * FS / n
    u = np.clip(np.log2(np.maximum(f, 1e-3) / 20.0) * G_PER_OCT, 0, G - 1)
    lo = np.minimum(u.astype(int), G - 2)
    fr = u - lo
    return S[..., lo] * (1 - fr) + S[..., lo + 1] * fr


def plain_reference(L, spread, focus, n=N, top_p=0.8):
    """Candidate 'plain': today's mean / soft-top formula on grid-averaged levels, peak included."""
    f = np.arange(L.shape[-1]) * FS / n
    fg = grid_hz()
    E = np.empty(L.shape[:-1] + (G,))
    for g in range(G):
        h = max(fg[g] * (2 ** (1 / 24) - 1), FS / n / 2)
        lo = np.searchsorted(f, fg[g] - h)
        E[..., g] = L[..., lo:max(np.searchsorted(f, fg[g] + h), lo + 1)].mean(-1)
    E = np.maximum(E, E.max(-1, keepdims=True) - 40.0)
    return reference(E, spread, focus, clip_db=None, top_p=top_p)


def cuts(L, S, smooth=1.0, lag=1, attack_ms=5.0, release_ms=120.0, max_cut=12.0, max_boost=6.0, thr=1.5):
    """Levels and threshold (F, bins) -> cut in dB per frame and bin: knee law, +-1 bin max, attack / release per hop.
    lag = frames between the analysed and the processed frame."""
    e = L - S
    if lag:
        e = np.concatenate([np.full((lag,) + e.shape[1:], -200.0), e[:-lag]])
    r = np.clip(smooth * knee(e, thr), -max_boost, max_cut)
    a = np.abs(r)
    pad = np.pad(a, ((0, 0), (1, 1)))
    wide = np.maximum(np.maximum(pad[:, :-2], a), pad[:, 2:])
    r = np.sign(smooth) * wide
    aa = 1 - np.exp(-HOP / (FS * attack_ms * 1e-3))
    ar = 1 - np.exp(-HOP / (FS * release_ms * 1e-3))
    s = np.zeros(r.shape[1])
    out = np.empty_like(r)
    for t in range(len(r)):
        s = s + np.where(np.abs(r[t]) > np.abs(s), aa, ar) * (r[t] - s)
        out[t] = s
    return out


def frame_count(n):
    """Number of STFT frames covering n samples."""
    return (n - 1 + N - HOP) // HOP + 1


def frames(x, n=N):
    """Mono x -> (F, n) frames; frame k ends at sample (k + 1) * HOP of x for every n."""
    F = frame_count(len(x))
    xp = np.zeros((F - 1) * HOP + n)
    m = min(len(x), len(xp) - (n - HOP))
    xp[n - HOP:n - HOP + m] = x[:m]
    return np.lib.stride_tricks.sliding_window_view(xp, n)[::HOP][:F]


def spectrum_levels(x, n=N):
    """Stereo x -> detail levels (F, n / 2 + 1) of the mean of the two channels' powers."""
    p = [np.abs(np.fft.rfft(frames(x[:, c], n) * window(n))) ** 2 for c in range(2)]
    return levels_db(0.5 * (p[0] + p[1]), n)


def apply_gains(x, r):
    """STFT apply: per-frame, per-bin cut r (dB), output delayed by 1984 samples."""
    w = window(N)
    n = len(x)
    g = 10 ** (-r / 20)
    out = np.zeros((n, 2))
    for ch in range(2):
        fo = np.fft.irfft(np.fft.rfft(frames(x[:, ch]) * w) * g, N) * w
        acc = np.zeros((len(fo) - 1) * HOP + N)
        for k in range(len(fo)):
            acc[k * HOP:k * HOP + N] += fo[k]
        out[LAT:, ch] = acc[N - HOP:N - HOP + n - LAT] / 1.5
    return out


def run(x, kind='env_clip', smooth=1.0, spread=1.0, focus=0.5, lag=1, n=N, offset_db=0.0):
    """Whole candidate chain -> dict(y, r (F, 1025), S (F, bins of n), L); offset_db lowers the threshold."""
    L = spectrum_levels(x, n)
    if kind == 'plain':
        S = to_bins(plain_reference(L, spread, focus, n), n)
    else:
        S = to_bins(reference(env_grid(L, n), spread, focus, 3.0 if kind == 'env_clip' else None), n)
    S = S - offset_db
    r = cuts(L, S, smooth, lag)
    if n != N:                                                      # max of the fine bins around each apply bin
        k = n // N
        pad = np.pad(r, ((0, 0), (k // 2, k // 2)), mode='edge')
        r = np.max([pad[:, j:j + r.shape[1]] for j in range(k + 1)], 0)[:, ::k]
    return dict(y=apply_gains(x, r), r=r, S=S, L=L)
