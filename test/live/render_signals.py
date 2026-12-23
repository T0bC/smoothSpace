#!/usr/bin/env python3
"""
render_signals.py -- renders the two test WAVs played into the device for a live comparison with the prototype.

What: writes resonance.wav (pink noise + three +12 dB, 0.3 oct resonances) and tones.wav (pink noise + six
      separated steady tones, each 12 dB over the noise in its sixth octave) plus a sidecar JSON per file and
      optional PNG plots, into test/sim/out/live/ (git-ignored). 48 kHz, 24-bit PCM, stereo with identical
      L / R (the device analyses the mid), peak -6 dBFS, 0.5 s digital silence before and after the 4 s
      signal, 10 ms raised-cosine fades at the signal edges. Fixed seeds: the files are bit-identical per run.
Why:  the Live test compares what the device does to these signals with the offline prototype's prediction for
      the same cases (cut accuracy on the resonances, notch behaviour on the tones); both sides must see the
      same audio, so the generators are the prototype's own (smothe_signals.py / smothe_decide.py).

Usage (project root):  conda run -n m4l-dev python test/live/render_signals.py [outdir]
"""
import hashlib
import json
import sys
import wave
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.signal import lfilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim"))
from smothe_dsp import peaking_coeffs               # noqa: E402
from smothe_signals import resonance_pink            # noqa: E402
from smothe_decide import _tone_scene                # noqa: E402

FS = 48000
PAD_S = 0.5                                          # digital silence before and after the signal
SIGNAL_S = 4.0
FADE_S = 0.010
PEAK_DBFS = -6.0
RESONANCE_HZ = (212.0, 946.0, 4227.0)                # band centres of the cut-accuracy case
RES_GAIN_DB = 12.0
RES_BW_OCT = 0.3
RES_SEED = 1
TONES_HZ = tuple(float(f) for f in np.round(330.0 * 2 ** (0.5 * np.arange(6)) / 7.0) * 7.0 + 3.0)   # 6 tones 0.5 oct apart
TONE_SEED = 9
DEFAULT_OUT = HERE.parent / "sim" / "out" / "live"


def build_resonance():
    """Mono pink noise with the three resonances: the first from resonance_pink, the others as further peaking bells in series."""
    n = int(SIGNAL_S * FS)
    _, res = resonance_pink(n, RESONANCE_HZ[0], RES_GAIN_DB, RES_BW_OCT, RES_SEED)
    y = res[:, 0]
    for f0 in RESONANCE_HZ[1:]:
        b, a = peaking_coeffs(f0, RES_GAIN_DB, RES_BW_OCT, FS)
        y = lfilter(b, a, y)
    return y


def build_tones():
    """Mono pink noise plus the steady tones of TONES_HZ (prototype's _tone_scene, left channel)."""
    return _tone_scene(int(SIGNAL_S * FS), np.array(TONES_HZ), np.random.default_rng(TONE_SEED))[:, 0]


def frame(x):
    """Peak-normalise to PEAK_DBFS, 10 ms raised-cosine fades on both edges, 0.5 s zeros before and after; returns mono float."""
    x = x * (10 ** (PEAK_DBFS / 20) / np.max(np.abs(x)))
    k = int(FADE_S * FS)
    ramp = 0.5 * (1 - np.cos(np.pi * np.arange(k) / k))
    x = x.copy()
    x[:k] *= ramp
    x[-k:] *= ramp[::-1]
    # the fades only lower samples, so the peak stays <= PEAK_DBFS
    pad = np.zeros(int(round(PAD_S * FS)))
    return np.concatenate([pad, x, pad])


def to_pcm24(x):
    """Mono float -> int32 24-bit samples (round, clip to +-8388607)."""
    return np.clip(np.round(x * 8388608.0), -8388607, 8388607).astype(np.int32)


def pcm_bytes(pcm):
    """Interleaved little-endian 24-bit bytes of a mono int32 array duplicated to L = R."""
    st = np.repeat(pcm[:, None], 2, axis=1).reshape(-1).astype("<i4")
    return st.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()


def write_wav(path, pcm):
    """Write the 48 kHz 24-bit stereo (L = R) WAV; returns the sha256 of the PCM data bytes."""
    raw = pcm_bytes(pcm)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(FS)
        w.writeframes(raw)
    return hashlib.sha256(raw).hexdigest()


def _psd(x):
    """Whitened (x f, pink -> flat) Welch PSD of the steady part of a framed mono signal."""
    seg = x[int((PAD_S + 0.1) * FS):int((PAD_S + SIGNAL_S - 0.1) * FS)]
    f, p = signal.welch(seg, FS, nperseg=16384)
    return f, p * f / 1000.0


def resonance_excess_db(x, f0):
    """Mean whitened PSD in the 1/3-oct window at f0 over the flank windows at +-2/3 oct (dB)."""
    f, p = _psd(x)
    win = lambda c: (f > c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))
    flank = np.mean(np.concatenate([p[win(f0 * 2 ** (2 / 3))], p[win(f0 * 2 ** (-2 / 3))]]))
    return float(10 * np.log10(np.mean(p[win(f0)]) / flank))


def tone_excess_db(x, f0):
    """Power in +-1/12 oct around the tone over the noise level (flanks 0.2..0.4 oct away) in that bandwidth (dB)."""
    f, p = _psd(x)
    lo, hi = f0 * 2 ** (-1 / 12), f0 * 2 ** (1 / 12)
    d = np.abs(np.log2(np.maximum(f, 1e-3) / f0))
    flank = np.mean(p[(d > 0.2) & (d < 0.4)])
    return float(10 * np.log10(np.sum(p[(f > lo) & (f < hi)]) * (f[1] - f[0]) / (flank * (hi - lo))))


def _plot(path, name, x, freqs, title):
    """PNG: waveform (top) and long-term spectrum with the target frequencies marked (bottom)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.5))
    t = np.arange(len(x)) / FS
    a1.plot(t, x, lw=0.4)
    a1.set(title=f"{name}: {title}", xlabel="time (s)", ylabel="amplitude", xlim=(0, len(x) / FS))
    f, p = signal.welch(x[int(PAD_S * FS):-int(PAD_S * FS)], FS, nperseg=16384)
    a2.semilogx(f[1:], 10 * np.log10(p[1:] + 1e-20), lw=0.8)
    for fr in freqs:
        a2.axvline(fr, color="tab:red", lw=0.8, alpha=0.7)
        a2.text(fr, a2.get_ylim()[1], f"{fr:g}", color="tab:red", fontsize=7, ha="center", va="bottom")
    a2.set(xlabel="frequency (Hz)", ylabel="PSD (dB/Hz)", xlim=(50, 20000))
    a2.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _plot_edges(path, framed):
    """PNG: first 30 ms around the signal start of both files (fade-in, silence before it)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 1, figsize=(10, 3.5))
    n0 = int(PAD_S * FS) - int(0.005 * FS)
    t = (np.arange(int(0.035 * FS)) - int(0.005 * FS)) * 1000.0 / FS
    for name, x in framed.items():
        ax.plot(t, x[n0:n0 + len(t)], lw=0.7, label=name)
    ax.axvline(10, color="gray", lw=0.6, ls="--")
    ax.set(title="signal start: 0.5 s silence, 10 ms fade-in", xlabel="ms from signal start", ylabel="amplitude")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def render_all(outdir=DEFAULT_OUT, plots=True):
    """Render both files + sidecars (+ plots) into outdir; returns {name: sidecar dict}."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    cases = {
        "resonance": dict(x=build_resonance(), freqs=RESONANCE_HZ, seed=RES_SEED, measure=resonance_excess_db,
                          generators=["resonance_pink", "peaking_coeffs", "pink_noise"],
                          extra=dict(gain_db=RES_GAIN_DB, bw_oct=RES_BW_OCT),
                          title="pink noise + 3 resonances (+12 dB, 0.3 oct)"),
        "tones": dict(x=build_tones(), freqs=TONES_HZ, seed=TONE_SEED, measure=tone_excess_db,
                      generators=["_tone_scene", "pink_noise"], extra=dict(tone_over_noise_db=12.0, tone_band_oct=1 / 6),
                      title="pink noise + 6 steady tones (+12 dB over the 1/6-oct noise)"),
    }
    out, framed = {}, {}
    for name, c in cases.items():
        x = frame(c["x"])
        pcm = to_pcm24(x)
        framed[name] = x
        sha = write_wav(outdir / f"{name}.wav", pcm)
        xs = pcm / 8388608.0
        meta = dict(file=f"{name}.wav", fs=FS, bits=24, channels=2, seed=c["seed"], frequencies_hz=[float(f) for f in c["freqs"]],
                    generators=c["generators"], sha256=sha, padding_s=PAD_S, signal_s=SIGNAL_S, fade_ms=FADE_S * 1000,
                    peak_dbfs=round(float(20 * np.log10(np.max(np.abs(xs)))), 2),
                    rms_dbfs=round(float(20 * np.log10(np.sqrt(np.mean(xs[int(PAD_S * FS):-int(PAD_S * FS)] ** 2)))), 2),
                    excess_db={f"{f:g}": round(c["measure"](xs, f), 2) for f in c["freqs"]},
                    excess_definition="Welch 16384 whitened by f: resonance = 1/3-oct window vs flanks at +-2/3 oct; tone = +-1/12 oct power vs noise 0.2..0.4 oct away",
                    **c["extra"])
        (outdir / f"{name}.json").write_text(json.dumps(meta, indent=2) + "\n")
        if plots:
            _plot(outdir / f"{name}.png", name, xs, c["freqs"], c["title"])
        out[name] = meta
    if plots:
        _plot_edges(outdir / "edges.png", framed)
    return out


def main(argv):
    """CLI: render into argv[1] or the default folder and print a short summary."""
    meta = render_all(argv[1] if len(argv) > 1 else DEFAULT_OUT)
    for name, m in meta.items():
        print(f"{name}.wav  peak {m['peak_dbfs']} dBFS  rms {m['rms_dbfs']} dBFS  sha256 {m['sha256'][:12]}")
        for f, e in m["excess_db"].items():
            print(f"    {f:>7} Hz  excess {e:5.1f} dB")


if __name__ == "__main__":
    main(sys.argv)
