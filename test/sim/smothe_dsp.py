"""Small numpy reference functions shared by the tests and the study / explainer scripts: node weights, knee,
attack / release, Space activity and the RBJ peaking bell.

This is what is left of the earlier 60-band prototype; it is not the spec of the device (gen/ and js/ are).
Units: levels in dB (mean-square, dB re 1.0), reductions in dB (positive = cut).
"""
from dataclasses import dataclass, field

import numpy as np

LN2 = np.log(2.0)


@dataclass
class Cfg:
    """Levels of the Space activity (space_f)."""
    space_lo_db: float = -70.0  # smoothstep of the sidechain band level over lo .. lo + span
    space_span_db: float = 30.0
    present_lo_db: float = -85.0  # ... times a ramp on the main band level (nothing to cut where the main is silent)
    present_span_db: float = 15.0


@dataclass
class Node:
    on: bool = True
    kind: str = 'bell'          # 'low' | 'bell' | 'high'
    freq: float = 1000.0
    amount: float = 0.0         # -1..+1
    width: float = 1.0          # octaves


@dataclass
class Params:
    """The default nodes (the gen~ Param defaults): two shelves that do nothing."""
    nodes: list = field(default_factory=lambda: [Node(True, 'low', 60.0, 0.0, 1.0),
                                                 Node(True, 'high', 16000.0, 0.0, 1.0)])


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
