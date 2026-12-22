#!/usr/bin/env python3
"""analyze_probe.py -- TEMP probe analyzer (remove together with the probe patch boxes, gen/lib/probe.genexpr, smothe_probe~.maxpat)

What: reads a stereo recording of the device while the probe is on (L = out1 = the probe pfft~ audio = bursts, R = out2 = markers, 1 at
      the first sample of each 64-sample pulse that gen~ writes into the probe buffer) and measures WHEN a pfft~ frame reads a
      buffer value written by gen~, relative to the input samples the frame contains:
        * markers M_j = first sample of every run of R > 0.5;
        * every frame that read a pulse produces a burst on L: a Hann-windowed cosine at bin 64 (BIN / N cycles per sample). The
          burst is demodulated at that frequency, the envelope centroid is the window centre C (to 1 sample);
        * the frame's first input sample is s = C - N / 2 - lat (lat = the measured pass-through delay, N - 64);
        * the burst belongs to the marker M_j with 0 <= M_j - s < 2 N; r = M_j - s = write time of the pulse relative to the frame's
          first input sample. A frame that reads the pulse at any time inside [M_j, M_j + 64) gives r in [r_true - 63, r_true],
          so r_true lies in [r, r + 64): the r window of all hits is [min r, max r + 64).
      Per marker the pulse position modulo the 512-sample hop, relative to the burst grid (s mod 512 of the hits), is printed, with
      the markers that produced no burst (expected: 7 of 8, one hop-grid position of 8 is read).
Why:  the timing of the FFT apply stage (gain write vs frame read) needs the real order of pfft~ and gen~ inside one signal vector.
Use:  python test/probe/analyze_probe.py file.wav [--N 2048 --lat 1984 --sr auto]      (conda env m4l-dev: numpy)
      The bin-64 burst is a 1 / N sized cosine (about -66 dBFS): record 24 / 32 bit, no limiter after the device.
"""
import struct
import sys
from pathlib import Path

import numpy as np

HOP, BIN, PULSE = 512, 64, 64


def read_wav(path):
    """(float array (frames, channels) scaled to +-1, sample rate) of a RIFF WAV: PCM 8 / 16 / 24 / 32 bit or IEEE float 32 / 64."""
    raw = Path(path).read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("not a RIFF / WAVE file: %s" % path)
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(raw):
        tag, size = raw[pos:pos + 4], struct.unpack("<I", raw[pos + 4:pos + 8])[0]
        body = raw[pos + 8:pos + 8 + size]
        if tag == b"fmt ":
            fmt = struct.unpack("<HHIIHH", body[:16])
            if fmt[0] == 0xFFFE and len(body) >= 26:            # WAVE_FORMAT_EXTENSIBLE: the real tag is the first GUID word
                fmt = (struct.unpack("<H", body[24:26])[0],) + fmt[1:]
        elif tag == b"data":
            data = body
        pos += 8 + size + (size & 1)
    if fmt is None or data is None:
        raise ValueError("fmt / data chunk missing")
    tag, chans, sr, _, _, bits = fmt
    if tag == 3 and bits in (32, 64):
        x = np.frombuffer(data[:len(data) // (bits // 8) * (bits // 8)], dtype="<f%d" % (bits // 8)).astype(float)
    elif tag == 1 and bits == 8:
        x = (np.frombuffer(data, dtype=np.uint8).astype(float) - 128.0) / 128.0
    elif tag == 1 and bits in (16, 32):
        x = np.frombuffer(data[:len(data) // (bits // 8) * (bits // 8)], dtype="<i%d" % (bits // 8)).astype(float) / 2.0 ** (bits - 1)
    elif tag == 1 and bits == 24:
        b = np.frombuffer(data[:len(data) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(v >= 1 << 23, v - (1 << 24), v).astype(float) / 2.0 ** 23
    else:
        raise ValueError("unsupported WAV format tag %d, %d bit" % (tag, bits))
    return x[:len(x) // chans * chans].reshape(-1, chans), sr


def find_markers(right):
    """Sample index of the first sample of every run of right > 0.5."""
    on = np.asarray(right) > 0.5
    return [int(i) for i in np.flatnonzero(on & ~np.concatenate(([False], on[:-1])))]


def find_bursts(left, n):
    """Window centres C (float, centroid of the bin-64 envelope) of all bursts in `left`."""
    left = np.asarray(left, float)
    ph = np.exp(-2j * np.pi * BIN / n * np.arange(len(left)))
    z = np.concatenate(([0j], np.cumsum(left * ph)))
    box = n // 8                                         # multiple of the 2f image period (n / 128): that image cancels exactly
    k = np.arange(len(left))
    lo, hi = np.clip(k - box // 2, 0, len(left)), np.clip(k + box // 2, 0, len(left))
    env = np.abs(z[hi] - z[lo]) / box                   # box mean over k - box/2 .. k + box/2 - 1, centred at k - 0.5
    env = np.concatenate((env[1:], [0.0]))               # env[i] is now centred at i + 0.5 (the centroid below adds the 0.5 back)
    top = env.max() if len(env) else 0.0
    if top <= 0.0:
        return []
    cent, i = [], 0
    above = env > 0.25 * top
    while i < len(env):
        if not above[i]:
            i += 1
            continue
        j = i
        while j < len(env) and above[j]:
            j += 1
        peak = i + int(np.argmax(env[i:j]))
        a, b = max(peak - n // 2, 0), min(peak + n // 2 + 1, len(env))
        w = env[a:b] * (env[a:b] > 0.02 * env[peak])
        cent.append(float((np.arange(a, b) * w).sum() / w.sum()) + 0.5)
        i = max(j, peak + n // 2)
    return cent


def analyze(left, right, n=2048, lat=None):
    """Measure the read timing. Returns a dict: markers (list), hits (list of dicts marker / burst_centre / s / r / pos),
    misses (markers without a burst), unmatched (burst centres without a marker), grid_phase (s mod 512 of the hits),
    r_window ((lo, hi) or None)."""
    lat = n - 64 if lat is None else lat
    markers = find_markers(right)
    hits, unmatched = [], []
    for c in find_bursts(left, n):
        s = int(round(c - n / 2 - lat))
        cand = [m for m in markers if 0 <= m - s < 2 * n]
        if len(cand) != 1:
            unmatched.append(c)
            continue
        hits.append({"marker": cand[0], "burst_centre": c, "s": s, "r": cand[0] - s})
    grid = int(np.median([h["s"] % HOP for h in hits])) if hits else None
    for h in hits:
        h["pos"] = (h["marker"] - grid) % HOP
    got = {h["marker"] for h in hits}
    window = (min(h["r"] for h in hits), max(h["r"] for h in hits) + PULSE) if hits else None
    return {"markers": markers, "hits": hits, "misses": [m for m in markers if m not in got], "unmatched": unmatched,
            "grid_phase": grid, "r_window": window}


def report(res, n, lat, sr):
    """Print the measurement as text (see the header)."""
    print("N %d  lat %d  sr %d  markers %d  bursts matched %d  unmatched %d" %
          (n, lat, sr, len(res["markers"]), len(res["hits"]), len(res["unmatched"])))
    print("burst grid phase (s mod %d): %s" % (HOP, res["grid_phase"]))
    for h in res["hits"]:
        print("  marker %9d  pulse pos mod %d vs grid: %3d  burst centre %.1f  frame start s %d  r = M - s = %d" %
              (h["marker"], HOP, h["pos"], h["burst_centre"], h["s"], h["r"]))
    print("markers without a burst: %d of %d" % (len(res["misses"]), len(res["markers"])))
    if res["grid_phase"] is not None:
        pos = sorted({(m - res["grid_phase"]) % HOP for m in res["misses"]})
        print("  pulse positions mod %d (vs grid) that were NOT read: %s" % (HOP, pos))
    if res["r_window"] is None:
        print("r window: none (no burst found)")
        return
    lo, hi = res["r_window"]
    print("r window: [%d, %d)   (r_true in [min r, max r + %d), pulse = %d samples)" % (lo, hi, PULSE, PULSE))
    print("for comparison (N - 64 = %d):" % (n - 64))
    for name, a, b in (("read when the newest sample arrives, previous vector's write", n - 128, n - 64),
                       ("read before the newest vector arrives, previous vector's write", n - 64, n),
                       ("one vector earlier than the first", n - 192, n - 128)):
        print("  [%d, %d)  %s%s" % (a, b, name, "   <== measured" if (lo, hi) == (a, b) else ""))


def main(argv):
    """Command line: file.wav [--N 2048 --lat 1984 --sr auto]; prints the report, returns 0."""
    args, opt, i = [], {"--N": "2048", "--lat": None, "--sr": "auto"}, 0
    while i < len(argv):
        if argv[i] in opt:
            opt[argv[i]] = argv[i + 1]
            i += 2
        else:
            args.append(argv[i])
            i += 1
    if len(args) != 1:
        print(__doc__)
        return 2
    data, sr = read_wav(args[0])
    if data.shape[1] < 2:
        print("need a stereo file (L = bursts, R = markers)")
        return 2
    if opt["--sr"] != "auto":
        sr = int(opt["--sr"])
    n = int(opt["--N"])
    lat = n - 64 if opt["--lat"] is None else int(opt["--lat"])
    report(analyze(data[:, 0], data[:, 1], n, lat), n, lat, sr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
