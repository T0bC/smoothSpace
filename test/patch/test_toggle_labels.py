"""Value names of the on / off live.text parameters in the packed device. Live (and the Ableton MCP set_device_parameter, which
matches value names) reads a live.text toggle's two states from its `automation` / `automationon` attributes. When both carry the
same word, the two values cannot be told apart, so a toggle must name them "Off" / "On", in the order of its parameter_enum.
The button text (`text` / `texton`) stays the control's name, so the face of the device does not change."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from amxd import iter_boxes, read_amxd  # noqa: E402

PATCH = json.loads(read_amxd(ROOT / "smotheSpace.amxd")[2])["patcher"]


def toggles():
    """Every parameter-enabled live.text in toggle mode (outputmode 1), keyed by varname."""
    return {b["varname"]: b for _, b in iter_boxes(PATCH)
            if b.get("maxclass") == "live.text" and b.get("parameter_enable") == 1 and b.get("outputmode") == 1}


def test_delta_and_enable_are_toggles():
    """The two known toggles exist (guards the generic tests below against an empty selection)."""
    assert {"Delta", "Enable"} <= set(toggles())


def test_toggle_value_names_are_off_on():
    """automation / automationon = the parameter_enum items, i.e. Off / On: distinct value names."""
    for name, b in toggles().items():
        enum = b["saved_attribute_attributes"]["valueof"]["parameter_enum"]
        assert enum == ["Off", "On"], name
        assert [b["automation"], b["automationon"]] == enum, name


def test_toggle_button_text_is_its_name():
    """The face keeps the control's name in both states (text = texton = parameter_shortname)."""
    for name, b in toggles().items():
        short = b["saved_attribute_attributes"]["valueof"]["parameter_shortname"]
        assert b["text"] == b["texton"] == short, name
