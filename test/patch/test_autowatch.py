"""Release scripts must not watch their files: a script that reloads in an open set starts from its default values,
and the next small drag then writes a wrong value into the real parameter."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from amxd import box_files, iter_boxes, read_amxd  # noqa: E402

ASSIGNMENT = re.compile(r"^[ \t]*autowatch[ \t]*=[ \t]*([^;]*);", re.M)


def patch():
    """Patch dict of the packed device."""
    return json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])


def autowatch_keys(value):
    """Every value of an "autowatch" key at any depth."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "autowatch":
                yield item
            yield from autowatch_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from autowatch_keys(item)


def test_every_host_script_turns_autowatch_off():
    scripts = {f.name: f for f in ROOT.glob("*.js")}
    used = {n for _, box in iter_boxes(patch()["patcher"]) for n in box_files(box) if n.endswith(".js")}
    assert used and used <= set(scripts), (used, sorted(scripts))
    assert {n: ASSIGNMENT.findall(f.read_text()) for n, f in scripts.items()} == {n: ["0"] for n in scripts}


def test_packed_device_has_autowatch_off():
    p = patch()
    values = list(autowatch_keys(p))
    assert values and set(values) == {0}, values
    v8ui = [b for _, b in iter_boxes(p["patcher"]) if b["maxclass"] == "v8ui"]
    assert [b.get("textfile", {}).get("autowatch") for b in v8ui] == [0, 0]
