"""Buffers written by gen/main.genexpr: ---spec (B x 6 frames every 512 samples) and ---gains (B reductions + 6 slot pairs
every control tick). Expected values: smothe_dsp.control_run on the same levels."""
import numpy as np

from smothe_gen import B, K, make, set_params, run_ticks
from smothe_dsp import Cfg, Params, control_run, range_mask
from test_smothe_control import levels, TOL


def bound(g):
    """Bind specBuf (360 frames, 1 ch) and gainsBuf (66 frames, 2 ch) the way the patch does at load."""
    g.set_buffer("specBuf", [0.0] * (B * 6))
    g.set_buffer("gainsBuf", [[0.0] * (B + 6), [0.0] * (B + 6)])


def test_spec_is_written_every_512_samples_with_the_six_fields():
    prm = Params(smooth=0.8, space=0.5, range_lo=60.0, range_hi=12000.0)
    L, Lsc = levels(32)
    g = make()
    set_params(g, prm)
    bound(g)
    run_ticks(g, L[:15], Lsc[:15])
    assert not any(g.buffer("specBuf"))                               # 15 ticks = 480 samples: nothing published yet
    run_ticks_more(g, L[15:16], Lsc[15:16])
    spec = np.array(g.buffer("specBuf")).reshape(B, 6)
    ref = control_run(L[:16], Lsc[:16], Cfg(), prm)
    rm = range_mask(Cfg(), prm.range_lo, prm.range_hi)
    assert np.max(np.abs(spec[:, 0] - L[15])) < 1e-9                   # L_i
    assert np.max(np.abs(spec[rm, 1] - ref["S"][15, rm])) < TOL        # S_i
    assert np.max(np.abs(spec[:, 2] - ref["rs"][15] * rm)) < TOL       # r_smooth_i after attack / release
    assert np.max(np.abs(spec[:, 3] - ref["rp"][15] * rm)) < TOL       # r_space_i after attack / release
    assert np.max(np.abs(spec[:, 4] - Lsc[15])) < 1e-9                 # Lsc_i
    assert np.max(np.abs(spec[:, 5] - ref["w"])) < 1e-12           # w_i
    assert np.abs(spec[rm, 2]).max() > 1.0 and np.abs(spec[rm, 3]).max() > 1.0


def run_ticks_more(g, L, Lsc):
    """Continue a run_ticks session by further control ticks (envelopes stay frozen)."""
    e, esc = g.data("bkE"), g.data("scE")
    for t in range(len(L)):
        for i in range(B):
            e[i] = 10.0 ** (L[t, i] / 10.0)
            esc[i] = 10.0 ** (Lsc[t, i] / 10.0)
        g.run([], n=K)


def test_spec_is_refreshed_every_512_samples_not_in_between():
    L, Lsc = levels(34)
    g = make()
    set_params(g, Params(smooth=0.8))
    bound(g)
    run_ticks(g, L[:16], Lsc[:16])
    first = list(g.buffer("specBuf"))
    run_ticks_more(g, L[16:31], Lsc[16:31])
    assert list(g.buffer("specBuf")) == first
    run_ticks_more(g, L[31:32], Lsc[31:32])
    second = np.array(g.buffer("specBuf")).reshape(B, 6)
    assert np.max(np.abs(second[:, 0] - L[31])) < 1e-9
    assert second[:, 0].tolist() != np.array(first).reshape(B, 6)[:, 0].tolist()


def test_gains_hold_the_delayed_reduction_per_band_and_empty_slots():
    prm = Params(smooth=0.9, mix=1.2, max_cut=15.0)
    L, Lsc = levels(40)
    g = make()
    set_params(g, prm)
    bound(g)
    run_ticks(g, L, Lsc)
    ref = control_run(L, Lsc, Cfg(), prm)
    gains = np.array(g.buffer("gainsBuf"))
    assert np.max(np.abs(gains[:B] - ref["r"][39 - 23])) < TOL         # Attack 5 ms: delay 23 ticks (test_smothe_gaindelay)
    assert np.abs(gains[:B]).max() > 1.0
    assert np.all(gains[B:] == 0.0) and np.all(np.array(g.data("gainsBuf", 1)) == 0.0)


def test_unbound_buffers_do_not_disturb_the_control_run():
    prm = Params(smooth=0.9)
    L, Lsc = levels(8)
    g = make()
    set_params(g, prm)
    got = run_ticks(g, L, Lsc)
    assert np.max(np.abs(got["rOut"] - control_run(L, Lsc, Cfg(), prm)["r"])) < TOL
