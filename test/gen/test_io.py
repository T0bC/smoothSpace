"""gen/io.genexpr, the outer gen~: output gain on the pfft~ audio, held input peaks and the sample rate into metaBuf."""
import re

import numpy as np
import pytest

from fft_engine_gen import ROOT
from genexpr_run import GenProgram
from amxd import expand_genexpr

SR = 48000


def make(sr=SR):
    g = GenProgram.from_file("gen/io.genexpr", root=ROOT, samplerate=sr)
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


@pytest.mark.parametrize("sr", [48000, 96000, 192000])
def test_output_gain_time_constant_is_2_ms_at_each_sample_rate(sr):
    g = make(sr)
    g.set_param("outGainDb", 12.0)
    n = sr // 500                                      # 2 ms
    got = run(g, n, in5=1.0, in6=1.0)[0][-1]
    target = 10 ** (12 / 20)
    assert (got - 1) / (target - 1) == pytest.approx(1 - np.exp(-1), abs=1e-9)


def test_meta_holds_input_peaks_and_sample_rate():
    g = make()
    run(g, in1=0.5, in2=-0.25, in3=0.125, in4=-1.0)
    meta = g.buffer("metaBuf", 0)
    assert list(meta[:5]) == [0.5, 0.25, 0.125, 1.0, SR]
    assert not any(meta[5:])


BAD = [np.nan, np.inf, -np.inf, 1e12]


def with_one_sample(value, channel, at=255, n=1024):
    """Six constant inputs, one sample of one input replaced by `value`."""
    ins = [[level] * n for level in (0.5, -0.25, 0.125, -1.0, 0.25, -0.5)]
    ins[channel - 1][at] = value
    return ins


@pytest.mark.parametrize("channel", [1, 2, 3, 4])
@pytest.mark.parametrize("bad", BAD)
def test_a_bad_sample_does_not_stay_in_a_held_peak(bad, channel):
    g, clean = make(), make()
    hit, ref = with_one_sample(bad, channel), with_one_sample(0.0, channel)
    for k in range(4):                                  # sample 255 is the first one written to the buffer
        g.run([c[k * 256:(k + 1) * 256] for c in hit])
        clean.run([c[k * 256:(k + 1) * 256] for c in ref])
        assert list(g.buffer("metaBuf", 0)[:5]) == list(clean.buffer("metaBuf", 0)[:5]), k
    assert g.buffer("metaBuf", 0)[channel - 1] == abs(hit[channel - 1][-1])


@pytest.mark.parametrize("channel", [5, 6])
@pytest.mark.parametrize("bad", BAD)
def test_a_bad_pfft_sample_becomes_silence(bad, channel):
    ins = with_one_sample(bad, channel)
    out = np.array(make().run(ins)[:2])
    want = np.array(ins[4:])
    want[channel - 5, 255] = 0.0
    assert np.array_equal(out, want)


def test_no_analysis_left():
    text = (ROOT / "gen" / "io.genexpr").read_text()
    assert re.findall(r"^Param (\w+)", text, re.M) == ["meterDecayMs", "outGainDb"]
    assert re.findall(r"^Buffer (\w+)", text, re.M) == ["metaBuf"]
    assert re.findall(r"^// @include (\S+)", text, re.M) == ["gen/lib/clean.genexpr", "gen/lib/out.genexpr"]
    assert "out1 = clean(in5) * outGSm;" in expand_genexpr("gen/io.genexpr")
