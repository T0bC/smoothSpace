"""Output stage of gen/main.genexpr (gen/lib/out.genexpr): the device is FFT only, so the gen~ outputs are the pfft~ audio
on in5 / in6 times the smoothed output gain; the main inputs in1 / in2 only feed the analysis. Expected values are the
inputs themselves (exact at 0 dB) and the linear gain 10^(dB / 20) (independent of the code)."""
import numpy as np

from smothe_gen import K, make, set_params
from smothe_dsp import Params


def noise(n, seed=5):
    return np.random.default_rng(seed).standard_normal((n, 2)) * 0.3


def feed(g, main, sc, pf):
    """Run the six gen~ inlets (main L / R, sidechain L / R, pfft~ L / R) over the whole signals; returns out (n, 2)."""
    n = len(main)
    o = g.run([main[:, 0].tolist(), main[:, 1].tolist(), sc[:, 0].tolist(), sc[:, 1].tolist(),
               pf[:, 0].tolist(), pf[:, 1].tolist()], n=n)
    return np.array(o).T


def test_output_is_the_pfft_audio_whatever_the_main_input_and_the_cuts_are():
    n = 8 * K
    main, sc, pf = noise(n, 1), noise(n, 2), noise(n, 3)
    g = make()
    set_params(g, Params(smooth=1.0, attack_ms=0.5, release_ms=10.0, space=1.0))   # strong analysis activity
    out = feed(g, main, sc, pf)
    assert np.array_equal(out, pf)                                                  # exact: in5 / in6 at 0 dB
    assert np.abs(main - pf).max() > 0.1                                            # the inputs really differ


def test_smooth_zero_passes_the_pfft_audio_exactly():
    n = 4 * K
    main, pf = noise(n, 4), noise(n, 6)
    g = make()
    set_params(g, Params(smooth=0.0))
    assert np.array_equal(feed(g, main, np.zeros((n, 2)), pf), pf)


def test_output_gain_scales_the_output_after_the_smoothing_settles():
    n = 4000
    pf = noise(n, 7)
    g = make()
    set_params(g, Params(smooth=0.0))
    g.set_param("outGainDb", -6.0)
    out = feed(g, noise(n, 8), np.zeros((n, 2)), pf)
    assert np.abs(out[n - 64:] - pf[n - 64:] * 10.0 ** (-6.0 / 20.0)).max() < 1e-12
    assert abs(out[0, 0]) > 0.7 * abs(pf[0, 0])                                     # the gain glides in: sample 0 is near unity


def test_output_gain_has_no_step_when_it_changes():
    g = make()
    set_params(g, Params(smooth=0.0))
    zero, one = [0.0] * 64, [1.0] * 64
    first = g.run([zero, zero, zero, zero, one, one], n=64)[0]
    g.set_param("outGainDb", 12.0)
    after = g.run([zero, zero, zero, zero, one, one], n=64)[0]
    assert first == [1.0] * 64
    assert 1.0 < after[0] < 1.1 and all(b >= a for a, b in zip(after, after[1:]))
