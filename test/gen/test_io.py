"""gen/io.genexpr, the outer gen~: output gain on the pfft~ audio, held input peaks and the sample rate into metaBuf."""
import re

import numpy as np
import pytest

from fft_engine_gen import ROOT
from genexpr_run import GenProgram
from amxd import expand_genexpr

SR = 48000


def make():
    g = GenProgram.from_file("gen/io.genexpr", root=ROOT, samplerate=SR)
    g.set_buffer("metaBuf", [0.0] * 16)
    return g


def run(g, n=1024, **levels):
    ins = [[levels.get("in%d" % k, 0.0)] * n for k in range(1, 7)]
    return g.run(ins)


def test_output_is_the_pfft_audio_at_unity_gain():
    o = run(make(), in1=0.9, in5=0.25, in6=-0.5)
    assert np.all(np.array(o[0]) == 0.25) and np.all(np.array(o[1]) == -0.5)


def test_output_equals_the_pfft_audio_whatever_in1_to_in4_are():
    n = 2048
    main, sc, pf = np.random.default_rng(3).standard_normal((3, 2, n)) * 0.3
    o = make().run([a.tolist() for a in (*main, *sc, *pf)])
    assert np.array_equal(np.array(o[:2]), pf)                  # exact: in5 / in6 at 0 dB
    assert np.abs(main - pf).max() > 0.1 and np.abs(sc - pf).max() > 0.1


def test_output_gain_has_no_step_when_it_changes():
    g = make()
    first = run(g, 64, in5=1.0, in6=1.0)[0]
    g.set_param("outGainDb", 12.0)
    after = run(g, 64, in5=1.0, in6=1.0)[0]
    assert first == [1.0] * 64
    assert 1.0 < after[0] < 1.1 and all(b >= a for a, b in zip(after, after[1:]))


def test_output_gain_lands_on_target():
    g = make()
    g.set_param("outGainDb", -6)
    o = run(g, 4096, in5=1.0, in6=1.0)
    assert o[0][-1] == pytest.approx(10 ** (-6 / 20)) and o[1][-1] == o[0][-1]


def test_meta_holds_input_peaks_and_sample_rate():
    g = make()
    run(g, in1=0.5, in2=-0.25, in3=0.125, in4=-1.0)
    meta = g.buffer("metaBuf", 0)
    assert list(meta[:5]) == [0.5, 0.25, 0.125, 1.0, SR]
    assert not any(meta[5:])


def test_no_analysis_left():
    text = (ROOT / "gen" / "io.genexpr").read_text()
    assert re.findall(r"^Param (\w+)", text, re.M) == ["meterDecayMs", "outGainDb"]
    assert re.findall(r"^Buffer (\w+)", text, re.M) == ["metaBuf"]
    assert re.findall(r"^// @include (\S+)", text, re.M) == ["gen/lib/out.genexpr"]
    assert "out1 = in5 * outGSm;" in expand_genexpr("gen/io.genexpr")
