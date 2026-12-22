"""Helpers for the smotheSpace gen~ tests: build the real gen/main.genexpr, load prototype parameters into its Params,
freeze the band envelopes at given levels and collect the control results tick by tick (no model of the unit lives here)."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "tools", ROOT / "test" / "sim"):
    sys.path.insert(0, str(_p))

from genexpr_run import GenProgram  # noqa: E402
from smothe_dsp import Cfg, Params, control_run  # noqa: E402

B, K = 60, 32
KIND = {"low": 0, "bell": 1, "high": 2}
GLOBAL = dict(smooth="smoothAmt", spread="spreadOct", focus="focusAmt", attack_ms="attackMs", release_ms="releaseMs",
              space="spaceAmt", space_attack_ms="spaceAttackMs", space_release_ms="spaceReleaseMs", max_cut="maxCutDb",
              max_boost="maxBoostDb", range_lo="rangeLoHz", range_hi="rangeHiHz", mix="mixAmt")


def make(sr=48000):
    """The shipped gen~ program (main.genexpr with every include expanded) at sample rate `sr`."""
    return GenProgram.from_file("gen/main.genexpr", root=ROOT, samplerate=sr)


def set_params(g, prm):
    """Copy a prototype Params into the program's Params (the six node slots not in prm.nodes are switched off)."""
    for k, name in GLOBAL.items():
        g.set_param(name, getattr(prm, k))
    g.set_param("notchesOn", 1 if prm.notches else 0)
    for n in range(6):
        node = prm.nodes[n] if n < len(prm.nodes) else None
        for suffix, val in (("On", 0 if node is None or not node.on else 1), ("Type", KIND[node.kind] if node else 1),
                            ("Freq", node.freq if node else 1000.0), ("Amt", node.amount if node else 0.0),
                            ("Width", node.width if node else 1.0)):
            g.set_param(f"n{n + 1}{suffix}", val)


def hold_levels(g):
    """Run one sample (coefficients get computed), then make the envelope one-poles hold: ea = 0 and silent input keep
    bkE / scE exactly where a test writes them."""
    g.run([], n=1)
    ea = g.data("bkEA")
    for i in range(B):
        ea[i] = 0.0


def run_ticks(g, L, Lsc=None, extra=()):
    """Feed band levels (dB, shape (T, B)) one control tick each; returns the Data snapshots per tick (T, B);
    `extra` = further Data names to snapshot."""
    hold_levels(g)
    L = np.asarray(L, float)
    Lsc = np.full_like(L, -120.0) if Lsc is None else np.asarray(Lsc, float)
    names = ("lvl", "lvlSc", "sRef", "rsOpen", "rpOpen", "rsSt", "rpSt", "rOut", "wnode") + tuple(extra)
    out = {n: [] for n in names}
    for t in range(len(L)):
        e, esc = g.data("bkE"), g.data("scE")
        for i in range(B):
            e[i] = 10.0 ** (L[t, i] / 10.0)
            esc[i] = 10.0 ** (Lsc[t, i] / 10.0)
        g.run([], n=K - 1 if t == 0 else K)
        for n in names:
            out[n].append(list(g.data(n)))
    return {n: np.array(v) for n, v in out.items()}
