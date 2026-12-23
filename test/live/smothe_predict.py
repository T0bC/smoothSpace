"""
smothe_predict.py -- offline prediction of what the smotheSpace device does to a test signal in Live.

What: runs the REAL gen~ core (gen/main.genexpr via tools/genexpr_run.py, Params at their gen~ defaults, which is what the
      device has in Live) over a signal (mono; the device sees L == R), and feeds the buffers it writes (---gains,
      ---binmap, ---notchdb) into an independent numpy model of the pfft~ patch (STFT N 2048, hop 512, Hann analysis and
      synthesis, divide by 1.5, Nyquist bin dropped, a frame [s, s + N) reads the buffers as gen~ left them at sample
      s + N - 65, per-bin cut = interpolated band reduction + notch dB, gain = 10^(-cut / 20), Delta = 1 - gain).
      The returned wet / delta are latency compensated: aligned with the dry input (Live compensates the 1984 samples).
      Results are cached on disk, keyed by sha256 of (signal, lead, tail, sample rate, gen sources, this module).
Why:  the Live test records the device on a test WAV; compare_live.py compares that recording with this prediction.
      The runner is slow (~17k samples/s), hence the cache. Only the buffer states a frame actually reads are kept,
      so a 7 s prediction needs a few MB instead of the 250 MB of per-tick notch snapshots.
"""
import hashlib
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "test" / "gen"))
from smothe_gen import make                          # noqa: E402  (also puts tools/ and test/sim on sys.path)

N, HOP, K, B = 2048, 512, 32, 60                     # pfft~ size, hop, gen~ control tick, bands
BINS = N // 2
READ_LAG = N - 65                                    # a frame starting at s reads the buffers written at s + N - 65
DEFAULT_CACHE = ROOT / "test" / "sim" / "out" / "live"
SOURCES = ("gen/main.genexpr", "tools/genexpr_run.py", "test/gen/smothe_gen.py")


def source_hash():
    """sha256 over everything the prediction depends on: gen sources, the runner, the apply model (this file)."""
    h = hashlib.sha256()
    files = [ROOT / p for p in SOURCES] + sorted((ROOT / "gen" / "lib").glob("*.genexpr")) + [Path(__file__)]
    for p in files:
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def cache_key(x, fs, lead, tail):
    """Cache key: sha256 of the signal samples, the padding, the sample rate and the source hash."""
    h = hashlib.sha256()
    h.update(np.ascontiguousarray(x, dtype=np.float64).tobytes())
    h.update(f"|{fs}|{lead}|{tail}|".encode())
    h.update(source_hash().encode())
    return h.hexdigest()[:24]


def frame_ticks(n):
    """Per STFT frame j: (start sample s, tick index m of the last control tick written at or before sample s + N - 65)."""
    frames = (n - 1 + N - HOP) // HOP + 1
    s = np.arange(frames) * HOP - (N - HOP)
    return s, (s + READ_LAG + 1) // K - 1


def run_core(x, fs, setup=None):
    """Run gen~ over x (length a multiple of K, mono into both channels), tick by tick. Returns per-tick gains (T, 60),
    the notch dB buffer only at the ticks the STFT frames read (dict tick -> (1024,)), and the binmap (lower, fraction)."""
    g = make(fs)
    if setup:
        setup(g)
    g.set_buffer("gainsBuf", [[0.0] * (B + 6), [0.0] * (B + 6)])
    g.set_buffer("specBuf", [0.0] * (B * 6))
    g.set_buffer("binmapBuf", [[0.0] * BINS, [0.0] * BINS])
    g.set_buffer("notchBuf", [0.0] * BINS)
    g.set_buffer("metaBuf", [0.0] * 16)
    _, ticks = frame_ticks(len(x))
    want = set(int(m) for m in ticks if m >= 0)
    gains, notch = [], {}
    xs = x.tolist()
    zero = [0.0] * K
    for c in range(len(x) // K):
        seg = xs[c * K:(c + 1) * K]
        g.run([seg, seg, zero, zero, zero, zero], n=K)
        gains.append(list(g.buffer("gainsBuf", 0)[:B]))
        if c in want:
            notch[c] = np.array(g.buffer("notchBuf"))
    return np.array(gains), notch, np.array(g.buffer("binmapBuf", 0)).astype(int), np.array(g.buffer("binmapBuf", 1))


def apply_model(x, gains, notch, lo, fr):
    """The pfft~ patch as an STFT: returns (wet, delta) at the natural (latency compensated) position. Delta = (1 - gain) X."""
    n = len(x)
    w = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
    starts, ticks = frame_ticks(n)
    acc_w = np.zeros(len(starts) * HOP + N)
    acc_d = np.zeros_like(acc_w)
    for j, (s, m) in enumerate(zip(starts, ticks)):
        seg = np.zeros(N)
        a, b = max(s, 0), min(s + N, n)
        seg[a - s:b - s] = x[a:b]
        if 0 <= m < len(gains):
            gb, nd = gains[m], notch[int(m)]
        else:
            gb, nd = np.zeros(B), np.zeros(BINS)
        cut = gb[lo] + fr * (gb[lo + 1] - gb[lo]) + nd
        gain = 10.0 ** (-cut / 20.0)
        spec = np.fft.rfft(seg * w)
        for acc, gv in ((acc_w, gain), (acc_d, 1.0 - gain)):
            sp = spec.copy()
            sp[:BINS] *= gv
            sp[BINS] = 0.0
            acc[j * HOP:j * HOP + N] += np.fft.irfft(sp, N) * w
    return acc_w[N - HOP:N - HOP + n] / 1.5, acc_d[N - HOP:N - HOP + n] / 1.5


def predict(clip, fs, lead_s=1.0, tail_s=1.0, cache_dir=DEFAULT_CACHE, setup=None):
    """Prediction for a one-shot clip: lead_s of silence, the clip, tail_s of silence, gen~ starting from its zero state.
    Returns dict(dry, wet, delta, start, key, cached): arrays of equal length (lead + clip + tail, rounded up to the
    control tick), `start` = sample where the clip begins. Cached on disk unless a `setup(g)` hook (own Params) is given."""
    lead, tail = int(round(lead_s * fs)), int(round(tail_s * fs))
    total = -(-(lead + len(clip) + tail) // K) * K
    x = np.zeros(total)
    x[lead:lead + len(clip)] = clip
    key = cache_key(x, fs, lead, tail)
    path = Path(cache_dir) / f"predict_{key}.npz" if cache_dir and setup is None else None
    if path is not None and path.exists():
        z = np.load(path)
        return dict(dry=x, wet=z["wet"], delta=z["delta"], start=lead, key=key, cached=True)
    gains, notch, lo, fr = run_core(x, fs, setup)
    wet, delta = apply_model(x, gains, notch, lo, fr)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, wet=wet, delta=delta)
    return dict(dry=x, wet=wet, delta=delta, start=lead, key=key, cached=False)
