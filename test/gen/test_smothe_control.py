"""Control math of gen/main.genexpr (reference, knee, reductions, Space f, attack / release, combine, Range) tick by tick.
Expected values: smothe_dsp.control_run on the same band levels (float64) and the case tables of test/smothe_cases.json.
The envelopes are frozen at the given levels (smothe_gen.run_ticks), so only the control stage is under test."""
import json

import numpy as np
import pytest

from smothe_gen import ROOT, B, K, make, set_params, run_ticks
from smothe_dsp import Cfg, Node, Params, knee, space_f, control_run, range_mask, smoothing_matrix

CASES = json.loads((ROOT / "test" / "smothe_cases.json").read_text())
# The gen kernel drops Gaussian weights below 1e-9 of the centre weight; with a level range of ~40 dB that moves a reference
# by far less than 1e-3 dB, which is the tolerance used where the reference is involved.
TOL = 1e-3


def levels(T=48):
    """Pink-ish tilt with a resonance that grows at tick 8, a second one at tick 20 and a moving sidechain."""
    rng = np.random.default_rng(3)
    base = -30.0 - 0.15 * np.arange(B) + rng.normal(0, 1.5, (T, B))
    base[8:, 30] += 12.0
    base[20:, 12] += 8.0
    base[20:, 48] -= 15.0
    sc = -75.0 + 30.0 * np.abs(np.sin(np.outer(np.arange(T) / 9.0, np.ones(B)) + np.arange(B) / 7.0))
    return base, sc


PARAM_SETS = {
    "default": Params(),
    "boost": Params(smooth=-0.6, focus=0.0, spread=0.25),
    "wide_focus": Params(smooth=1.0, focus=1.0, spread=3.0, attack_ms=0.5, release_ms=30.0, max_cut=20.0),
    "space": Params(smooth=0.3, space=0.7, max_cut=10.0, space_attack_ms=3.0, space_release_ms=40.0),
    "mix_range": Params(space=0.4, mix=1.5, range_lo=100.0, range_hi=8000.0, max_boost=3.0, smooth=-0.4),
}


@pytest.mark.parametrize("name", list(PARAM_SETS))
def test_every_tick_matches_control_run(name):
    prm = PARAM_SETS[name]
    L, Lsc = levels()
    g = make()
    set_params(g, prm)
    got = run_ticks(g, L, Lsc)
    ref = control_run(L, Lsc, Cfg(), prm)
    assert np.max(np.abs(got["rOut"] - ref["r"])) < TOL
    rm = range_mask(Cfg(), prm.range_lo, prm.range_hi)
    assert np.max(np.abs(got["sRef"][:, rm] - ref["S"][:, rm])) < TOL
    assert np.max(np.abs(got["rsSt"][:, rm] - ref["rs"][:, rm])) < TOL
    assert np.max(np.abs(got["rpSt"][:, rm] - ref["rp"][:, rm])) < TOL
    assert np.max(np.abs(got["rsOpen"][:, rm] - ref["r_smooth"][:, rm])) < TOL
    assert np.max(np.abs(got["rpOpen"][:, rm] - ref["r_space"][:, rm])) < TOL


def test_bands_outside_range_cost_nothing_and_cut_nothing():
    prm = Params(smooth=1.0, range_lo=500.0, range_hi=2000.0)
    L, Lsc = levels(16)
    g = make()
    set_params(g, prm)
    got = run_ticks(g, L, Lsc)
    rm = range_mask(Cfg(), 500.0, 2000.0)
    assert rm.sum() == 12
    assert np.all(got["rOut"][:, ~rm] == 0.0) and np.all(got["rsSt"][:, ~rm] == 0.0)
    assert np.all(got["sRef"][:, ~rm] == got["lvl"][:, ~rm])            # no reference is built where nothing is cut
    assert np.abs(got["rOut"][:, rm]).max() > 1.0


@pytest.mark.parametrize("idx", range(5))
def test_reference_matches_smoothing_cases(idx):
    c = CASES["smoothing"][idx]
    prm = Params(spread=c["spread"], focus=c["focus"])
    g = make()
    set_params(g, prm)
    got = run_ticks(g, np.array([c["L"]]))
    assert np.max(np.abs(got["sRef"][0] - np.array(c["S"]))) < TOL + 1e-4      # table rounded to 4 decimals


@pytest.mark.parametrize("idx", range(3))
def test_open_loop_smooth_reduction_matches_cases(idx):
    c = CASES["reductions"][idx]
    nodes = [Node(n["on"], n["kind"], n["freq"], n["amount"], n["width"]) for n in CASES["nodes"][1]["nodes"]]   # the weights of this case
    prm = Params(smooth=c["smooth"], max_cut=c["max_cut"], max_boost=c["max_boost"], nodes=nodes)
    g = make()
    set_params(g, prm)
    got = run_ticks(g, np.array([c["L"]]))
    assert np.max(np.abs(got["rsOpen"][0] - np.array(c["r_smooth"]))) < TOL + 1e-4
    assert np.max(np.abs(got["sRef"][0] - np.array(c["S"]))) < TOL + 1e-4
    assert np.max(np.abs(got["wnode"][0] - np.array(c["w"]))) < 1e-4
    assert np.abs(got["rsOpen"][0]).max() > 1.0                          # the case really has a resonance to cut


def test_open_loop_space_reduction_matches_the_case():
    c = CASES["space"]
    g = make()
    set_params(g, Params(smooth=0.0, space=c["space"], max_cut=c["max_cut"]))
    got = run_ticks(g, np.array([c["L"]]), np.array([c["Lsc"]]))
    assert np.max(np.abs(got["rpOpen"][0] - np.array(c["r_space"]))) < 1e-4
    assert np.abs(got["rpOpen"][0]).max() > 1.0


def test_knee_function_matches_prototype():
    g = make()
    e = np.linspace(-6.0, 12.0, 73)
    for thr in (0.5, 1.5, 4.0):
        got = np.array([g.call("kneeDb", x, thr) for x in e])
        assert np.max(np.abs(got - knee(e, thr))) < 1e-12


def test_space_activity_matches_prototype():
    g = make()
    cfg = Cfg()
    lsc, lm = np.meshgrid(np.linspace(-90, -30, 13), np.linspace(-100, -60, 9))
    got = np.array([g.call("spaceF", a, b) for a, b in zip(lsc.ravel(), lm.ravel())])
    assert np.max(np.abs(got - space_f(lsc.ravel(), lm.ravel(), cfg))) < 1e-12
    assert got.max() == pytest.approx(1.0) and got.min() == 0.0


def test_control_ticks_every_32_samples():
    g = make()
    g.run([], n=31)
    assert g.history("tickN") == 0
    g.run([], n=1)
    assert g.history("tickN") == 1
    g.run([], n=32 * 5 + 7)
    assert g.history("tickN") == 6


def test_first_tick_sees_the_levels_after_exactly_32_samples():
    L, Lsc = levels(2)
    g = make()
    got = run_ticks(g, L[:1])
    assert np.max(np.abs(got["lvl"][0] - L[0])) < 1e-9
    assert g.history("tickN") == 1


def test_sample_rate_changes_the_attack_release_times():
    prm = Params(smooth=1.0, attack_ms=20.0, release_ms=300.0)
    L, Lsc = levels(24)
    g = make(44100)
    set_params(g, prm)
    got = run_ticks(g, L, Lsc)
    ref = control_run(L, Lsc, Cfg(fs=44100.0), prm)
    assert np.max(np.abs(got["rOut"] - ref["r"])) < TOL


def test_kernel_is_rebuilt_only_when_spread_changes_and_matches_the_prototype_row():
    g = make()
    run_ticks(g, np.full((1, B), -40.0))
    g.data("kern")[3] = 123.0                          # marker: an untouched kernel keeps it
    g.run([], n=K)
    assert g.data("kern")[3] == 123.0
    g.set_param("spreadOct", 2.0)
    g.run([], n=K)
    row = smoothing_matrix(Cfg(), 2.0)[30]
    kern, rsum = np.array(g.data("kern")), g.data("kRow")[30]
    got = kern[np.abs(np.arange(B) - 30)] / rsum
    assert np.max(np.abs(got - row)) < 1e-8             # dropped weights are below 1e-9 of the centre weight
