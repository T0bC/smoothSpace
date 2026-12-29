"""Helpers for the FFT engine tests: build the real gen/fft_engine.genexpr and feed it full-spectrum STFT frames
(2048 samples per frame, one per bin, as pfft~ with the full-spectrum flag does) and collect what it publishes."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "test" / "sim"):
    sys.path.insert(0, str(_p))

from genexpr_run import GenProgram  # noqa: E402
import smothe_bincurve as bc  # noqa: E402

N, BINS = 2048, 1025


def spectra(x):
    """Stereo or mono signal -> full complex spectra (F, N) per channel, Hann frames with hop 512 (as the model)."""
    x = np.atleast_2d(x.T).T
    return [np.fft.fft(bc.frames(x[:, c]) * bc.window(N)) for c in range(x.shape[1])]


class Engine:
    """The shipped program with its two buffers bound."""

    def __init__(self, sr=48000, **params):
        self.g = GenProgram.from_file("gen/fft_engine.genexpr", root=ROOT, samplerate=4 * sr)
        meta = [0.0] * 16
        meta[4] = float(sr)
        self.g.set_buffer("metaBuf", meta)
        self.g.set_buffer("dispBuf", [[0.0] * BINS for _ in range(4)])
        self.set(**params)

    def set(self, **params):
        for k, v in params.items():
            self.g.set_param(k, v)

    def frame(self, left, right, sc, sc_right=None):
        """One frame (complex arrays of N; sidechain left and right, right None = the same as left) -> (outL, outR
        complex, disp array 4 x 1025 = S, Smooth cut, Space cut, Space reduction present in the total)."""
        sc_right = sc if sc_right is None else sc_right
        ins = [left.real, left.imag, right.real, right.imag, sc.real, sc.imag, sc_right.real, sc_right.imag,
               np.arange(N)]
        o = self.g.run([a.tolist() for a in ins])
        disp = np.array([self.g.data("dispBuf", c) for c in range(4)])
        return np.array(o[0]) + 1j * np.array(o[1]), np.array(o[2]) + 1j * np.array(o[3]), disp


def run(x, sc=None, sr=48000, **params):
    """Signals (n, 2) main and sidechain -> dict of per-frame arrays: outL, outR, inL, S, rs, rp, rd."""
    e = Engine(sr, **params)
    L, R = spectra(x)
    ScL, ScR = (np.zeros_like(L),) * 2 if sc is None else spectra(sc)
    out = dict(outL=[], outR=[], S=[], rs=[], rp=[], rd=[])
    for t in range(len(L)):
        a, b, d = e.frame(L[t], R[t], ScL[t], ScR[t])
        for k, v in zip(("outL", "outR", "S", "rs", "rp", "rd"), (a, b, d[0], d[1], d[2], d[3])):
            out[k].append(v)
    res = {k: np.array(v) for k, v in out.items()}
    res.update(inL=L, inR=R)
    return res
