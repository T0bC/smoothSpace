"""WHAT  The JavaScript engine of the demo page (tools/genexpr_js.py) against the Python runner of the same gen~ source.
WHY   The page must show what the device does; both translations run gen/fft_engine.genexpr on the same frames.
USAGE conda run -n m4l-dev python -m pytest test/site/test_engine_js.py  (needs macOS jsc)
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import genexpr_js  # noqa: E402
from genexpr_run import GenError, GenProgram  # noqa: E402
from run_tests import find_jsc  # noqa: E402

N, SR = 2048, 48000.0
TOL = 1e-9
ENGINE = "gen/fft_engine.genexpr"


def frames(seed, count):
    """`count` frames of the 9 engine inputs: spectra of noise plus a few drifting sines, L != R, a sidechain."""
    rng = np.random.default_rng(seed)
    t = np.arange(N + 512 * count) / SR
    main = 0.01 * rng.standard_normal((2, len(t)))
    main[0] += 0.3 * np.sin(2 * np.pi * 420 * t) + 0.1 * np.sin(2 * np.pi * 3100 * t)
    main[1] += 0.25 * np.sin(2 * np.pi * 1300 * t)
    sc = 0.003 * rng.standard_normal((2, len(t))) + 0.2 * np.sin(2 * np.pi * 700 * t) * (t < 0.07)
    win = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
    out = np.zeros((count, 9, N))
    for f in range(count):
        for k, x in enumerate((main[0], main[1], sc[0], sc[1])):
            z = np.fft.fft(x[512 * f:512 * f + N] * win)
            out[f, 2 * k], out[f, 2 * k + 1] = z.real, z.imag
        out[f, 8] = np.arange(N)
    return out


def python_run(data, steps):
    """Per frame: (4 outputs, dispBuf 4 x 1025) from the Python runner; steps[f] = Params set before frame f."""
    g = GenProgram.from_file(ENGINE, root=ROOT, samplerate=4 * SR)
    meta = [0.0] * 16
    meta[4] = SR
    g.set_buffer("metaBuf", meta)
    g.set_buffer("dispBuf", [[0.0] * 1025 for _ in range(4)])
    outs, disps = [], []
    for f in range(len(data)):
        for k, v in steps.get(f, {}).items():
            g.set_param(k, v)
        outs.append(g.run([row.tolist() for row in data[f]]))
        disps.append([list(g.data("dispBuf", c)) for c in range(4)])
    hist = {k: g.history(k) for k in ("kRad", "scMax", "rawMax", "binLo", "binHi", "envWidthOct", "ready")}
    return np.array(outs), np.array(disps), hist


DRIVER = """
var window = this;
load(arguments[0]);
var buf = read(arguments[1], "binary");
var all = new Float64Array(buf.buffer);
var steps = JSON.parse(arguments[2]);
var count = all.length / (9 * 2048);
var e = window.SMOOTH_ENGINE.create();
var meta = new Float64Array(16);
meta[4] = 48000;
var disp = [0, 1, 2, 3].map(function () { return new Float64Array(1025); });
e.setBuffer("metaBuf", [meta]);
e.setBuffer("dispBuf", disp);
var res = { outs: [], disps: [], hist: {} };
for (var f = 0; f < count; f++) {
    var st = steps[f] || {};
    for (var k in st) e.setParam(k, st[k]);
    var ins = [];
    for (var c = 0; c < 9; c++) ins.push(all.subarray((f * 9 + c) * 2048, (f * 9 + c + 1) * 2048));
    var out = e.run(ins, 2048);
    res.outs.push(out.map(function (a) { return Array.from(a); }));
    res.disps.push(disp.map(function (a) { return Array.from(a); }));
}
["kRad", "scMax", "rawMax", "binLo", "binHi", "envWidthOct", "ready"].forEach(function (n) { res.hist[n] = e.history(n); });
print(JSON.stringify(res));
"""


def js_run(tmp_path, data, steps):
    """The same run through the generated engine under jsc."""
    (tmp_path / "engine.js").write_text(genexpr_js.engine_source(ROOT / ENGINE, ROOT))
    (tmp_path / "driver.js").write_text(DRIVER)
    data.astype("<f8").tofile(tmp_path / "in.bin")
    cmd = [find_jsc(), str(tmp_path / "driver.js"), "--", str(tmp_path / "engine.js"), str(tmp_path / "in.bin"),
           json.dumps(steps)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    r = json.loads(p.stdout)
    return np.array(r["outs"]), np.array(r["disps"]), r["hist"]


FAST = dict(attackMs=0.5, releaseMs=10, spaceAttackMs=0.5, spaceReleaseMs=10)
CASES = {
    "defaults": {0: dict()},
    "nodes_negative": {0: dict(smoothAmt=-0.8, n1Amt=0.7, n2On=1, n2Freq=420, n2Amt=1, n2Width=0.5, n3On=1,
                               n3Freq=1300, n3Amt=-0.6, n6Amt=-1, focusAmt=0, **FAST),
                       2: dict(n2Freq=3100, smoothAmt=0.9)},
    "width_delta": {0: dict(spaceAmt=1, spaceWidthOct=0.2, deltaOn=1, mixAmt=1.7, maxCutDb=24, **FAST),
                    3: dict(spaceWidthOct=0, spaceFullAtDb=40, spaceNoneAtDb=20)},
    "crossed_range_spread": {0: dict(rangeLoHz=5000, rangeHiHz=200, spreadOct=2.5, focusAmt=1, smoothAmt=1, **FAST),
                             2: dict(spreadOct=0.3), 4: dict(rangeLoHz=20, rangeHiHz=30000, spaceAmt=0)},
}


@pytest.mark.parametrize("name", list(CASES))
def test_engine_js_equals_python_runner(tmp_path, name):
    data = frames(3, 6)
    steps = CASES[name]
    pout, pdisp, phist = python_run(data, steps)
    jout, jdisp, jhist = js_run(tmp_path, data, {str(k): v for k, v in steps.items()})
    assert np.abs(pdisp[-1, 1] + pdisp[-1, 2]).max() > 1.0, "the case must cut or boost something"
    assert np.abs(pdisp - jdisp).max() < TOL
    assert np.abs(pout - jout).max() < 1e-6
    for k in phist:
        assert abs(phist[k] - jhist[k]) < TOL, k


@pytest.mark.parametrize("src, word", [
    ("History h(0); while (h < 3) { h += 1; } out1 = h;", "while"),
    ("Delay d(10); d.write(in1); out1 = d.read(1);", "Delay"),
    ("out1 = sin(in1);", "sin"),
    ("out1 = in1 % 3;", "%"),
])
def test_unsupported_construct_is_named(src, word):
    with pytest.raises(GenError) as e:
        genexpr_js.translate(src)
    assert word in str(e.value)
