#!/usr/bin/env python3
"""
compare_live.py -- offline compare of a Live recording of the smotheSpace device with its predicted behaviour.

What: for a test WAV (resonance / tones, rendered by render_signals.py) played ONCE as a one-shot clip through the device
      and recorded from the master, it
      1. predicts the output offline (smothe_predict.py: the real gen~ core + the pfft~ STFT model, zero state, 1 s of
         silence before and after the clip, latency compensated, cached in test/sim/out/live/),
      2. finds where the clip sits in each recording by cross-correlation with the predicted clip output (exact to 1 sample; reports
         the offset, the peak ratio = peak / largest value more than 10 ms away, and the polarity),
      3. reports per recording, over the clip's 5 s: the residual (recorded - predicted) RMS relative to the predicted RMS
         in dB per channel, and the best-fit gain; per target frequency the cut depth (level of the dry reference minus
         level of the recording, 1/6 octave Welch power) next to the predicted one and the resonance / tone excess left.
      Recordings: --wet (device on), --delta (device on, Delta on; compared with the predicted (1 - g) X), --dry (device
      off / bypass; must equal the input: routing check, also used as the cut depth reference when given).
Why:  the Live test must show whether the device does what the offline model says; this prints the numbers and writes
      them as JSON (test/sim/out/live/compare_<signal>.json). Always exits 0: it only reports.

Usage (project root):
    conda run -n m4l-dev python test/live/compare_live.py --signal resonance --wet rec_wet.wav [--delta rec_delta.wav]
        [--dry rec_dry.wav] [--plot] [--lead 1] [--tail 1] [--outdir DIR] [--cache DIR] [--nperseg 16384]
    --signal = name in test/sim/out/live/ (resonance, tones) or a path to a WAV with a sidecar JSON next to it.
Recording setup: clip once on an audio track with the device, master recorded 7-8 s or more, starting before the clip
(the start offset may be anything); stereo, 48 kHz, float or 24-bit. Device Params = gen~ defaults.
"""
import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal as sps

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import smothe_predict as sp                                         # noqa: E402
from render_signals import resonance_excess_db, tone_excess_db      # noqa: E402

DEFAULT_DIR = sp.DEFAULT_CACHE
GUARD = 480                                                         # samples (10 ms) around the correlation peak ignored for the peak ratio (the delta is narrow band)
EDGE_S = 0.05                                                       # active signal region = clip signal minus this at both ends


@dataclass
class Layout:
    """Where things sit in a test clip: pad_s of silence, signal_s of signal, pad_s of silence (sample rate fs)."""
    pad_s: float
    signal_s: float
    fs: int

    def span(self, start, clip_len):
        """(a, b) sample range of the whole clip when it begins at `start`."""
        return start, start + clip_len

    def active(self, start):
        """(a, b) sample range of the steady signal part (the fades at its edges left out) when the clip begins at `start`."""
        return (start + int(round((self.pad_s + EDGE_S) * self.fs)),
                start + int(round((self.pad_s + self.signal_s - EDGE_S) * self.fs)))


def load_wav(path):
    """(fs, samples (n, channels) float64) of a WAV file (float or PCM)."""
    x, fs = sf.read(str(path), dtype="float64", always_2d=True)
    return fs, x


def load_signal(arg, outdir):
    """Resolve --signal (name in outdir or a WAV path): (stem, mono clip, Layout, target frequencies, kind)."""
    p = Path(arg)
    if not p.exists():
        p = Path(outdir) / f"{arg}.wav"
    fs, x = load_wav(p)
    side = json.loads(p.with_suffix(".json").read_text()) if p.with_suffix(".json").exists() else {}
    lay = Layout(side.get("padding_s", 0.5), side.get("signal_s", len(x) / fs - 1.0), fs)
    kind = "tones" if "tones" in p.stem else "resonance"
    return p.stem, x.mean(axis=1), lay, [float(f) for f in side.get("frequencies_hz", [])], kind


def find_offset(rec, clip):
    """Where the clip begins in the recording: (offset in samples, peak ratio, polarity +-1), by FFT cross-correlation
    of the (first-differenced, i.e. roughly whitened) recording with the clip. offset may be negative (recording starts inside the clip)."""
    c = sps.fftconvolve(np.diff(rec, prepend=0.0), np.diff(clip, prepend=0.0)[::-1], mode="full")     # first difference: pink noise -> sharp peak
    a = np.abs(c)
    k = int(np.argmax(a))
    far = np.ones(len(a), bool)
    far[max(k - GUARD, 0):k + GUARD + 1] = False
    second = a[far].max() if far.any() else 0.0
    return k - (len(clip) - 1), float(a[k] / second) if second > 0 else float("inf"), 1 if c[k] >= 0 else -1


def to_pred_frame(rec, offset, lead, n):
    """The recording laid on the prediction's time axis: out[p] = rec[p - lead + offset] (zeros where the recording has
    nothing); returns (out (n, ch), valid range (lo, hi) in prediction samples)."""
    out = np.zeros((n, rec.shape[1]))
    shift = offset - lead                                           # rec index = p + shift
    a, b = max(0, -shift), min(n, len(rec) - shift)
    if b > a:
        out[a:b] = rec[a + shift:b + shift]
    return out, (a, max(a, b))


def rms(x):
    """Root mean square (0 for an empty array)."""
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


def db(x):
    """20 log10 of an amplitude, floored at -400 dB."""
    return float(20.0 * np.log10(max(x, 1e-20)))


def residual_db(rec, ref):
    """RMS(rec - ref) relative to RMS(ref), in dB (rec, ref 1-D over the same samples)."""
    return db(rms(rec - ref) / max(rms(ref), 1e-30))


def best_gain(rec, ref):
    """Least-squares gain g of rec = g * ref over the samples (signed)."""
    return float(np.dot(rec, ref) / max(np.dot(ref, ref), 1e-30))


def band_power(x, f0, fs, nperseg):
    """Welch power in the 1/6 octave band around f0."""
    f, p = sps.welch(x, fs, nperseg=min(nperseg, len(x)))
    return float(np.sum(p[(f >= f0 * 2 ** (-1 / 12)) & (f <= f0 * 2 ** (1 / 12))]))


def cut_depth_db(ref, x, f0, fs, nperseg=16384):
    """Level of ref minus level of x in the 1/6 octave band at f0 (dB): positive = x is quieter there."""
    return 10.0 * float(np.log10(band_power(ref, f0, fs, nperseg) / max(band_power(x, f0, fs, nperseg), 1e-30)))


def excess(kind, x, f0):
    """Resonance / tone excess over its surroundings (render_signals' definitions), in dB."""
    return (tone_excess_db if kind == "tones" else resonance_excess_db)(x, f0)


def analyse_one(rec, clip, lay, pred, ref):
    """One recording against its reference (prediction or input): alignment + per channel residual + best gain.
    Returns (result dict, aligned recording in the prediction frame, valid range)."""
    rec = np.asarray(rec, float)
    rec = rec if rec.ndim == 2 else rec[:, None]
    tmpl = ref[pred["start"]:pred["start"] + len(clip)]                 # what the recording should contain (the delta is not the dry clip)
    off, ratio, pol = find_offset(rec.mean(axis=1), tmpl if np.any(tmpl) else clip)
    al, valid = to_pred_frame(rec, off, pred["start"], len(ref))
    a, b = lay.span(pred["start"], len(clip))
    lo, hi = max(a, valid[0]), min(b, valid[1])
    names = ["L", "R"] if rec.shape[1] >= 2 else ["M"]
    res = {"offset": off, "offset_s": round(off / lay.fs, 6), "peak_ratio": round(ratio, 2), "polarity": pol,
           "coverage": round(max(hi - lo, 0) / (b - a), 4), "residual_db": {}, "gain_db": None}
    for i, nm in enumerate(names):
        res["residual_db"][nm] = round(residual_db(al[lo:hi, i], ref[lo:hi]), 3) if hi > lo else None
    g = best_gain(al[lo:hi].mean(axis=1), ref[lo:hi]) if hi > lo else 0.0
    res["gain_db"] = round(db(abs(g)), 4)
    warn = []
    if ratio < 3.0:
        warn.append("alignment unreliable: peak ratio < 3 (recording does not contain the clip?)")
    if res["coverage"] < 1.0:
        warn.append(f"recording covers only {100 * res['coverage']:.0f} % of the clip")
    if warn:
        res["warnings"] = warn
    return res, al, valid


def target_rows(kind, freqs, lay, pred, wet_al, ref, nperseg):
    """Per target frequency: measured and predicted cut depth (reference `ref` resp. the input) and the excess left."""
    a, b = lay.active(pred["start"])
    w = wet_al.mean(axis=1)
    rows = []
    for f0 in freqs:
        rows.append({"freq": f0,
                     "cut_db": round(cut_depth_db(ref[a:b], w[a:b], f0, lay.fs, nperseg), 3),
                     "pred_cut_db": round(cut_depth_db(pred["dry"][a:b], pred["wet"][a:b], f0, lay.fs, nperseg), 3),
                     "excess_in_db": round(excess(kind, pred["dry"][a:b], f0), 2),
                     "excess_rec_db": round(excess(kind, w[a:b], f0), 2),
                     "excess_pred_db": round(excess(kind, pred["wet"][a:b], f0), 2)})
    return rows


def analyse(clip, lay, freqs, kind, wet=None, delta=None, dry=None, lead_s=1.0, tail_s=1.0, cache_dir=DEFAULT_DIR, nperseg=16384):
    """Whole comparison: prediction (cached) + every given recording (arrays (n, ch)). Returns the result dict that is
    also written as JSON; keys wet / delta / dry when given, "_arrays" = spectra material for the optional plot."""
    pred = sp.predict(clip, lay.fs, lead_s, tail_s, cache_dir=cache_dir)
    out = {"prediction": {"key": pred["key"], "cached": pred["cached"], "samples": len(pred["wet"])}}
    al, valid = {}, {}
    for name, rec, ref in (("wet", wet, pred["wet"]), ("delta", delta, pred["delta"]), ("dry", dry, pred["dry"])):
        if rec is not None:
            out[name], al[name], valid[name] = analyse_one(rec, clip, lay, pred, ref)
    if "wet" in out:
        a, b = lay.active(pred["start"])
        full = lambda n: n in valid and valid[n][0] <= a and b <= valid[n][1]
        ref, ref_name = (al["dry"].mean(axis=1), "dry recording") if full("dry") else (pred["dry"], "input")
        out["wet"]["cut_reference"] = ref_name
        if full("wet"):
            out["wet"]["targets"] = target_rows(kind, freqs, lay, pred, al["wet"], ref, nperseg)
            out["_arrays"] = {"dry": ref[a:b], "pred": pred["wet"][a:b], "rec": al["wet"].mean(axis=1)[a:b]}
        else:
            out["wet"]["targets"] = []
            out["wet"].setdefault("warnings", []).append("signal part not fully recorded: no per-frequency metrics")
    return out


def format_table(res, stem):
    """The short human readable table."""
    lines = [f"compare_live: {stem}   prediction {'cached' if res['prediction']['cached'] else 'computed'} ({res['prediction']['key']})"]
    for name, title in (("wet", "wet vs predicted wet"), ("delta", "delta vs predicted delta"), ("dry", "dry vs input (null)")):
        r = res.get(name)
        if not r:
            continue
        rd = "  ".join(f"{k} {v:+.1f}" if v is not None else f"{k} n/a" for k, v in r["residual_db"].items())
        lines.append(f"{title}: offset {r['offset']} samples ({r['offset_s']:.4f} s), peak ratio {r['peak_ratio']:.1f}, "
                     f"polarity {r['polarity']:+d}, coverage {100 * r['coverage']:.0f} %")
        lines.append(f"    residual re predicted RMS (dB): {rd}   best gain {r['gain_db']:+.2f} dB")
        for w in r.get("warnings", []):
            lines.append(f"    WARNING: {w}")
        if r.get("targets"):
            lines.append(f"    cut depth (dB, reference = {r['cut_reference']}) and excess left (dB):")
            lines.append("      freq Hz   measured  predicted  diff   excess in / rec / pred")
            for t in r["targets"]:
                lines.append(f"      {t['freq']:7.0f}   {t['cut_db']:7.2f}   {t['pred_cut_db']:8.2f}  {t['cut_db'] - t['pred_cut_db']:+5.2f}"
                             f"   {t['excess_in_db']:5.1f} / {t['excess_rec_db']:5.1f} / {t['excess_pred_db']:5.1f}")
    return "\n".join(lines)


def plot(path, arrays, fs, freqs, stem):
    """PNG: Welch spectrum of the signal part: dry, recorded wet, predicted wet, with the targets marked."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(10, 5))
    for key, lab in (("dry", "dry"), ("rec", "recorded wet"), ("pred", "predicted wet")):
        f, p = sps.welch(arrays[key], fs, nperseg=16384)
        ax.semilogx(f[1:], 10 * np.log10(p[1:] + 1e-20), lw=0.8, label=lab)
    for f0 in freqs:
        ax.axvline(f0, color="tab:red", lw=0.6, alpha=0.6)
    ax.set(title=stem, xlabel="frequency (Hz)", ylabel="PSD (dB/Hz)", xlim=(50, 20000))
    ax.legend()
    ax.grid(True, which="both", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main(argv=None):
    """CLI: prints the table, writes compare_<signal>.json (and a PNG with --plot). Always returns 0."""
    ap = argparse.ArgumentParser(description="Compare a Live recording of smotheSpace with the offline prediction.")
    ap.add_argument("--signal", required=True)
    ap.add_argument("--wet", required=True)
    ap.add_argument("--delta")
    ap.add_argument("--dry")
    ap.add_argument("--plot", action="store_true")
    ap.add_argument("--lead", type=float, default=1.0, help="silence before the clip in the prediction (s)")
    ap.add_argument("--tail", type=float, default=1.0, help="silence after the clip in the prediction (s)")
    ap.add_argument("--outdir", default=str(DEFAULT_DIR))
    ap.add_argument("--cache", default=None, help="prediction cache folder (default: --outdir)")
    ap.add_argument("--nperseg", type=int, default=16384)
    args = ap.parse_args(argv)
    stem, clip, lay, freqs, kind = load_signal(args.signal, args.outdir)
    recs = {}
    for name in ("wet", "delta", "dry"):
        path = getattr(args, name)
        if path:
            fs, x = load_wav(path)
            if fs != lay.fs:
                print(f"WARNING: {path} is {fs} Hz, the clip {lay.fs} Hz: offsets and metrics are meaningless")
            recs[name] = x
    res = analyse(clip, lay, freqs, kind, lead_s=args.lead, tail_s=args.tail, cache_dir=args.cache or args.outdir,
                  nperseg=args.nperseg, **recs)
    arrays = res.pop("_arrays", None)
    print(format_table(res, stem))
    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"compare_{stem}.json").write_text(json.dumps(res, indent=2) + "\n")
    print("JSON:", json.dumps(res, separators=(",", ":")))
    if args.plot and arrays:
        plot(out / f"compare_{stem}.png", arrays, lay.fs, freqs, stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
