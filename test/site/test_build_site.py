"""WHAT  The files tools/build_site.py writes for the demo page: the engine, the second view script, the view boxes and
      the controls that have no box of their own on screen.
WHY   The page runs from these generated files only.
USAGE conda run -n m4l-dev python -m pytest test/site/test_build_site.py  (needs macOS jsc)
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_site  # noqa: E402
from run_tests import find_jsc  # noqa: E402

DRIVER = """
var window = this;
var dir = arguments[0];
load(dir + "/info.js");
load(dir + "/modules.js");
load(dir + "/engine.js");
var e = window.SMOOTH_ENGINE.create();
e.setParam("maxCutDb", 99);
var bad = "";
try { e.setParam("nope", 1); } catch (x) { bad = String(x.message); }
print(JSON.stringify({ views: window.DEVICE_VIEWS, hidden: window.DEVICE_HIDDEN, strip: window.SHIM.files["node_strip.js"],
                       patch: window.DEVICE_PATCH, bad: bad }));
"""


def test_built_files_load_and_hold_the_device_data(tmp_path):
    build_site.main(tmp_path)
    out = tmp_path / "device"
    (tmp_path / "driver.js").write_text(DRIVER)
    p = subprocess.run([find_jsc(), str(tmp_path / "driver.js"), "--", str(out)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stdout[-1000:] + p.stderr[-1000:]
    r = json.loads(p.stdout)
    views = {v["file"]: v["rect"] for v in r["views"]}
    assert views == {"main_view.js": [58.0, 4.0, 360.0, 133.0], "node_strip.js": [58.0, 153.0, 360.0, 12.0]}
    assert r["strip"] == (ROOT / "node_strip.js").read_text(encoding="utf-8")
    assert not (out / "node_strip.js").exists()
    hidden = {c["id"]: c for c in r["hidden"]}
    shown = {c["id"] for c in r["patch"]}
    assert hidden["n2Freq"]["init"] == 200 and hidden["n2Freq"]["max"] == 20000
    assert {"n%dOn" % k for k in range(1, 7)} <= set(hidden) and "rangeHiHz" in hidden
    assert not shown & set(hidden)
    assert "nope" in r["bad"]
