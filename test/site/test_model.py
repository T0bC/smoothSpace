"""WHAT  The demo page's model (site/model.js) and signal loops (site/signals.js) with the generated engine.
WHY   The page's figures must be on the device's level scale, move like the device and repeat exactly.
USAGE conda run -n m4l-dev python -m pytest test/site/test_model.py  (needs macOS jsc)
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_site  # noqa: E402
import genexpr_js  # noqa: E402
import patch  # noqa: E402
from run_tests import find_jsc  # noqa: E402

RES = [420, 1300, 3100]


@pytest.fixture(scope="module")
def js(tmp_path_factory):
    """Run one check of model_checks.js against a freshly generated engine and control list."""
    d = tmp_path_factory.mktemp("page")
    (d / "info.js").write_text(build_site.info_source())
    (d / "engine.js").write_text(genexpr_js.engine_source(ROOT / "gen/fft_engine.genexpr", ROOT))

    def run(check, arg=None):
        cmd = [find_jsc(), str(ROOT / "test/site/model_checks.js"), "--", str(d / "info.js"), str(d / "engine.js"),
               str(ROOT), check] + ([json.dumps(arg)] if arg is not None else [])
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
        return json.loads(p.stdout)
    return run


def test_full_scale_sine_reads_0_db_in_engine_and_display(js):
    r = js("sine")
    assert abs(r["main"]) < 0.001 and abs(r["sc"]) < 0.001
    assert abs(r["tilt"] - 3 * math.log2(1500 / 1000)) < 0.001
    # periodic Hann, 8192 points, unnormalised: N/4 at the bin of the sine, N/8 beside it
    assert r["view"] == pytest.approx([1024, 2048, 1024], abs=0.01)
    assert r["viewSc"] == pytest.approx(1024, abs=0.01)
    assert r["meta"] == pytest.approx([1, 1, 0.5, 0.5, 48000], abs=0.003)      # held peaks decay a little between crests)


def test_loops_are_seamless_and_at_their_level(js):
    r = js("signals")
    assert list(r) == ["pad_lead", "pad_bass", "ringing"]
    assert r["ringing"]["parts"]["sc"] is None
    for sid, scene in r.items():
        assert scene["label"] and scene["text"].endswith(".")
        for part in scene["parts"].values():
            if part:
                assert part["len"] == 192000 and part["finite"]
                assert 0.05 < part["peak"] < 0.6 and part["rms"] > 0.005
                assert part["seam"] <= part["step"], sid
    for sid in ("pad_lead", "pad_bass"):
        assert -20 < 20 * math.log10(r[sid]["parts"]["main"]["peak"]) < -16


def test_loops_are_synthesised_in_under_a_second(js):
    assert js("gen_time")["seconds"] < 1.0


def test_default_settings_cut_the_resonances_and_the_lead(js):
    rows = js("cuts", {"scene": "pad_lead", "res": RES})["rows"]
    for hz in RES:
        assert 4 <= max(r["smooth"][str(hz)] for r in rows) <= 11, hz
        assert 4 <= max(r["res"][str(hz)] for r in rows) <= 12.001, hz
    assert all(r["median"] < 2 for r in rows)
    assert 4 <= max(r["space"] for r in rows) <= 6.001
    assert min(r["space"] for r in rows) < 1.5


@pytest.mark.parametrize("scene", ["pad_bass", "ringing"])
def test_default_settings_show_cuts_in_the_other_scenes(js, scene):
    rows = js("cuts", {"scene": scene, "res": RES})["rows"]
    assert 4 <= max(r["max"] for r in rows) <= 12.001
    assert all(r["median"] < 2.5 for r in rows)
    space = max(r["space"] for r in rows)
    assert space == 0 if scene == "ringing" else 4 <= space <= 6.001


def test_space_needs_the_sidechain(js):
    r = js("nosc")
    assert r["withSc"] > 4 and r["without"] == 0


def test_seek_repeats_and_advance_wraps(js):
    r = js("seek")
    assert r["diff"] == 0 and r["moved"] > 0.5 and r["same"]
    assert abs(r["at"] - 3.9) < 512 / 48000
    assert abs(r["wrapped"] - (r["at"] + 0.2 - 4)) < 1e-6
    assert abs(r["jumped"] - (r["wrapped"] + 1000.5) % 4) < 1e-6
    assert r["pause"] < 0.5


def test_params_reach_the_engine_and_stay_across_scenes(js):
    r = js("params")
    assert r["before"] > 3 and r["off"] == 0 and r["kept"] == 0 and r["scene"] == "ringing"


def test_model_is_fast_enough(js):
    assert js("speed")["msPerSecond"] < 150


def patch_param(control, value):
    """What the patch sends to the gen~ Params for a control value: follow its cords through `*` and `expr` boxes to
    the `prepend <param>` boxes (the patch source is the expected side of the test)."""
    _sections, boxes = patch.load()
    lines = []
    for f in sorted((ROOT / "src/patch/sections").glob("*.json")):
        lines += json.loads(f.read_text())["lines"]
    ids = {(b.get("varname") or bid): bid for bid, (_s, b) in boxes.items()}
    out = []

    def walk(bid, v):
        for item in lines:
            line = item.get("patchline", item)
            if line["source"][0] != bid or line["source"][1] != 0:
                continue
            dst = line["destination"][0]
            text = boxes[dst][1].get("text", "")
            word, _, rest = text.partition(" ")
            if word == "prepend":
                out.append([rest, v])
            elif word == "*":
                walk(dst, v * float(rest))
            elif word == "expr":
                env = {"log": math.log, "sqrt": math.sqrt, "sinh": math.sinh, "f1": v}
                walk(dst, eval(rest.replace("$f1", "f1"), {"__builtins__": {}}, env))
    walk(ids[control], value)
    return out


CONTROLS = [("deltaOn", 1), ("smoothAmt", -35), ("spreadOct", 2.2), ("focusAmt", 80), ("attackMs", 17),
            ("releaseMs", 300), ("spaceAmt", 70), ("spaceAttackMs", 25), ("spaceReleaseMs", 250),
            ("spaceFocusAmt", 0), ("spaceFocusAmt", 66), ("spaceWidthAmt", 80), ("maxCutDb", 18), ("maxBoostDb", 3),
            ("mixAmt", 130), ("outGainDb", -4), ("rangeLoHz", 120), ("rangeHiHz", 9000), ("n1On", 0), ("n1Type", 2),
            ("n1Freq", 250), ("n1Amt", -40), ("n1Q", 0.7), ("n1Q", 4), ("n4Q", 1.4142), ("n6Amt", 25), ("n3Freq", 900)]


def test_controls_map_to_params_as_the_patch_wires_them(js):
    r = js("controls", CONTROLS)
    for (cid, v), got, back in zip(CONTROLS, r["to"], r["back"]):
        want = patch_param(cid, v)
        assert want, cid
        assert [n for n, _ in got] == [n for n, _ in want], cid
        assert [x for _, x in got] == pytest.approx([x for _, x in want], abs=1e-9), cid
        if cid.startswith(("n", "range")):
            assert back[0][0] == cid and back[0][1] == pytest.approx(v, abs=1e-9)


def test_view_only_controls_send_nothing(js):
    assert js("controls", [["viewOut", 1], ["scType", 1], ["scChannel", 0]])["to"] == [[], [], []]
