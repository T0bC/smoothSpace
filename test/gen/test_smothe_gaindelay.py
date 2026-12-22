"""Gain-stream delay of gen/main.genexpr: the reductions in gainsBuf frames 0..59 lead the pfft~ frame centre by the look-ahead
LA = min(Attack, 10 ms), so the core delays the stream by D = N/2 - 64 - LA samples (N 2048: 960 - LA), kept as a ring of
per-tick snapshots (K = 32), rounded to whole ticks. Expected values: the formula in plain numbers, and the core's own rOut
per tick (the undelayed reduction) shifted by the expected number of ticks."""
import numpy as np
import pytest

from smothe_gen import B, K, make, set_params, run_ticks
from smothe_dsp import Params
from test_smothe_control import levels
from test_smothe_publish import bound


def ticks_expected(att_ms, sr):
    """D / K rounded half up, D = 960 - LA, LA = min(att, 10 ms) in samples clamped to 0..960."""
    la = min(max(min(att_ms, 10.0) * 0.001 * sr, 0.0), 960.0)
    return int(np.floor((960.0 - la) / K + 0.5))


@pytest.mark.parametrize("att,sr,ticks", [
    (5.0, 48000, 23),      # LA 240 -> D 720 = 22.5 ticks -> 23 (rounding error +16 samples = 0.33 ms)
    (10.0, 48000, 15),     # LA 480 -> D 480
    (2.0, 48000, 27),      # LA  96 -> D 864
    (0.5, 48000, 29),      # LA  24 -> D 936 = 29.25 ticks
    (0.5, 8000, 30),       # LA   4 -> D 956: LA of about 0 gives the full 960 samples = 30 ticks
    (500.0, 48000, 15),    # Attack above 10 ms counts as 10 ms
    (5.0, 96000, 15),      # LA 480 at 96 kHz
    (10.0, 96000, 0),      # LA 960 = the whole N/2 - 64: no delay
    (10.0, 192000, 0),     # LA 1920 is clamped to 960
])
def test_delay_function_gives_the_whole_ticks(att, sr, ticks):
    g = make()
    got = g.call("gdTicks", att, sr, 2048, 64, K, 32)
    assert got == ticks
    assert ticks_expected(att, sr) == ticks                                # the test's own formula agrees with the table


@pytest.mark.parametrize("att", [0.5, 2.0, 5.0, 10.0, 50.0])
def test_gains_frames_are_the_reduction_delayed_by_the_expected_ticks(att):
    prm = Params(smooth=0.9, attack_ms=att, release_ms=40.0)
    L, Lsc = levels(72)
    g = make()
    set_params(g, prm)
    bound(g)
    got = run_ticks(g, L, Lsc, extra=("gainsBuf",))
    d = ticks_expected(att, 48000)
    gains = got["gainsBuf"][:, :B]
    r = got["rOut"]
    assert np.abs(r).max() > 1.0
    for t in range(len(L)):
        want = r[t - d] if t >= d else np.zeros(B)
        assert np.max(np.abs(gains[t] - want)) < 1e-12, f"tick {t}"
    # the check is sharp: one tick earlier / later is a different stream
    t = 40
    assert np.max(np.abs(r[t - d] - r[t - d - 1])) > 1e-3 and np.max(np.abs(r[t - d] - r[t - d + 1])) > 1e-3


def test_gain_value_at_a_sample_is_unchanged_inside_a_tick():
    L, Lsc = levels(40)
    g = make()
    set_params(g, Params(smooth=0.9))
    bound(g)
    run_ticks(g, L[:36], Lsc[:36])
    before = list(g.buffer("gainsBuf", 0))
    g.run([], n=K - 1)
    assert list(g.buffer("gainsBuf", 0)) == before                              # frames change only at a tick sample
    g.run([], n=1)
    assert list(g.buffer("gainsBuf", 0)) != before
