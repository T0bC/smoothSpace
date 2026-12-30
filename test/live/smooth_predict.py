"""
smooth_predict.py -- offline prediction of what the smoothSpace device does to a test signal in Live.

What: runs the REAL gen~ engine (gen/fft_engine.genexpr via tools/genexpr_run.py, Params at their gen~ defaults, which is
      what the device has in Live) over the STFT frames of a signal (mono; the device sees L == R; N 2048, hop 512, Hann,
      silent sidechain) and overlap-adds its output spectra like pfft~ (Hann synthesis, divide by 1.5). Delta = input
      minus output per bin (0 at the Nyquist bin,
      which the engine never outputs). The returned wet / delta are latency compensated: aligned with the dry input (Live compensates
      the 1984 samples). Results are cached on disk, keyed by sha256 of (signal, lead, tail, sample rate, gen source
      with its includes, the Python files used).
Why:  the Live test records the device on a test WAV; compare_live.py compares that recording with this prediction.
      The runner is slow, hence the cache.
"""
import hashlib
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "test" / "gen"))
from fft_engine_gen import N, bc, run                # noqa: E402  (also puts tools/ and test/sim on sys.path)
from amxd import expand_genexpr                      # noqa: E402

HOP = 512
DEFAULT_CACHE = ROOT / "test" / "sim" / "out" / "live"
SOURCES = ("tools/genexpr_run.py", "tools/amxd.py", "test/gen/fft_engine_gen.py", "test/sim/smooth_bincurve.py",
           "test/sim/smooth_dsp.py")


def source_hash():
    """sha256 over everything the prediction depends on: the engine with its includes, the Python files, this module."""
    h = hashlib.sha256(expand_genexpr("gen/fft_engine.genexpr").encode())
    for p in [ROOT / q for q in SOURCES] + [Path(__file__)]:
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


def synthesise(spec, n):
    """pfft~ output side: full spectra (frames, N) -> the first n samples, aligned with the analysed input."""
    frames = np.fft.ifft(spec).real * bc.window(N)
    acc = np.zeros((len(frames) - 1) * HOP + N)
    for k, frame in enumerate(frames):
        acc[k * HOP:k * HOP + N] += frame
    return acc[N - HOP:N - HOP + n] / 1.5


def process(x, fs, **params):
    """Run the engine over mono x (into both channels) -> (wet, delta), each as long as x and latency compensated."""
    r = run(np.stack([x, x], 1), sr=fs, **params)
    cut = r["inL"] - r["outL"]
    cut[:, N // 2] = 0                               # the engine outputs the Nyquist bin as zero, with Delta too
    return synthesise(r["outL"], len(x)), synthesise(cut, len(x))


def predict(clip, fs, lead_s=1.0, tail_s=1.0, cache_dir=DEFAULT_CACHE):
    """Prediction for a one-shot clip: lead_s of silence, the clip, tail_s of silence, gen~ starting from its zero state.
    Returns dict(dry, wet, delta, start, key, cached): arrays of equal length (lead + clip + tail), `start` = sample
    where the clip begins. Cached on disk unless cache_dir is None."""
    lead, tail = int(round(lead_s * fs)), int(round(tail_s * fs))
    x = np.zeros(lead + len(clip) + tail)
    x[lead:lead + len(clip)] = clip
    key = cache_key(x, fs, lead, tail)
    path = Path(cache_dir) / f"predict_{key}.npz" if cache_dir else None
    if path is not None and path.exists():
        z = np.load(path)
        return dict(dry=x, wet=z["wet"], delta=z["delta"], start=lead, key=key, cached=True)
    wet, delta = process(x, fs)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, wet=wet, delta=delta)
    return dict(dry=x, wet=wet, delta=delta, start=lead, key=key, cached=False)
