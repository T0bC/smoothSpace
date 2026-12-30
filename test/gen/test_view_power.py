"""gen/view_power.genexpr, the gen~ of the display pfft~: per bin the root of the mean power of left and right, for the
main signal and for the sidechain. Fed with the spectra of real Hann frames."""
import numpy as np
import pytest

from fft_engine_gen import ROOT, Engine, bc
from genexpr_run import GenProgram

N = 2048


def signal(seed, level=0.3):
    """Noise and two tones, one frame long."""
    t = np.arange(N)
    rng = np.random.default_rng(seed)
    f1, f2 = rng.uniform(20, 900, 2)
    return level * (np.sin(2 * np.pi * f1 * t / N) + 0.5 * np.sin(2 * np.pi * f2 * t / N) + 0.2 * rng.standard_normal(N))


def frame(x):
    """One frame of signal -> its complex spectrum behind the Hann window."""
    return np.fft.fft(x * bc.window(N))


def view(left, right, sc_left, sc_right):
    """Four complex spectra -> (main, sidechain) magnitudes of the shipped gen code."""
    g = GenProgram.from_file("gen/view_power.genexpr", root=ROOT, samplerate=48000)
    ins = [part.tolist() for s in (left, right, sc_left, sc_right) for part in (s.real, s.imag)]
    main, sc = g.run(ins)
    return np.array(main), np.array(sc)


ZERO = np.zeros(N, complex)


@pytest.mark.parametrize("sign", [1, -1])
def test_equal_or_opposite_sides_read_as_one_channel(sign):
    a, b = frame(signal(1)), frame(signal(2))
    main, sc = view(a, sign * a, b, sign * b)
    assert np.abs(a).max() > 50 and np.abs(b).max() > 50
    assert main == pytest.approx(np.abs(a), rel=1e-12)
    assert sc == pytest.approx(np.abs(b), rel=1e-12)


def test_one_side_only_is_3_db_down():
    a, b = frame(signal(3)), frame(signal(4))
    main, sc = view(a, ZERO, ZERO, b)
    assert main == pytest.approx(np.abs(a) / np.sqrt(2), rel=1e-12)
    assert sc == pytest.approx(np.abs(b) / np.sqrt(2), rel=1e-12)


def test_different_signals_give_the_root_of_the_mean_power():
    l, r, sl, sr = (frame(signal(k)) for k in (5, 6, 7, 8))
    main, sc = view(l, r, sl, sr)
    assert main == pytest.approx(np.sqrt((np.abs(l) ** 2 + np.abs(r) ** 2) / 2), rel=1e-12)
    assert sc == pytest.approx(np.sqrt((np.abs(sl) ** 2 + np.abs(sr) ** 2) / 2), rel=1e-12)


def test_main_and_sidechain_do_not_mix():
    a = frame(signal(9))
    main, sc = view(a, a, ZERO, ZERO)
    assert main.max() > 50 and not sc.any()
    main, sc = view(ZERO, ZERO, a, a)
    assert sc.max() > 50 and not main.any()


@pytest.mark.parametrize("kind", ["opposite", "independent"])
def test_the_drawn_power_is_the_power_the_engine_analyses(kind):
    """The engine's detail levels of a wide frame follow from the display's magnitudes of the same spectra."""
    left = signal(10)
    right = -left if kind == "opposite" else signal(11)
    L, R = frame(left), frame(right)
    e = Engine()
    e.frame(L, R, ZERO)
    engine_db = np.array(e.g.data("mainLevelDbTab"))[1:1024]
    p = view(L, R, ZERO, ZERO)[0] ** 2
    detail = (p[:1023] + 2 * p[1:1024] + p[2:1025]) / 4
    view_db = 10 * np.log10(np.maximum(detail / (0.625 * (N / 4) ** 2), 1e-12))
    assert view_db.max() > -30
    assert engine_db == pytest.approx(view_db, abs=1e-6)
