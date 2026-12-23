"""Value names of the on / off live.text parameters in the packed device. Live (and the Ableton MCP set_device_parameter, which
matches value names) reads a live.text toggle's two states from its `automation` / `automationon` attributes. When both carry the
same word, the two values cannot be told apart, so a toggle must name them "Off" / "On", in the order of its parameter_enum.
The button text (`text` / `texton`) is the control's name; the small square button Delta shows one glyph instead (Analyze
draws a picture; its text is the name)."""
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


def test_expected_toggles_exist():
    """Delta, Analyze, Out and the six node switches are toggles (guards the generic tests below against an empty selection)."""
    assert set(toggles()) == {"deltaOn", "analyzeOn", "viewOut"} | {"n%dOn" % n for n in range(1, 7)}


def test_toggle_value_names_are_off_on():
    """automation / automationon = the parameter_enum items, i.e. Off / On: distinct value names."""
    for name, b in toggles().items():
        enum = b["saved_attribute_attributes"]["valueof"]["parameter_enum"]
        assert enum == ["Off", "On"], name
        assert [b["automation"], b["automationon"]] == enum, name


def test_toggle_button_text_is_its_name():
    """The face is the same in both states: the parameter_shortname, or the glyph of the 16 px Delta button."""
    glyphs = {"deltaOn": "Δ"}
    for name, b in toggles().items():
        short = glyphs.get(name, b["saved_attribute_attributes"]["valueof"]["parameter_shortname"])
        assert b["text"] == b["texton"] == short, name


def test_out_button_info_text_and_look():
    """The Out button says what it shows, that the sound is unchanged and that Delta wins; theme colours like Delta."""
    out, delta = toggles()["viewOut"], toggles()["deltaOn"]
    text = out["annotation"]
    for phrase in ("output spectrum", "left after the cuts", "does not change the sound", "Delta has priority"):
        assert phrase in text, phrase
    assert out["text"] == "Out"
    colour_keys = lambda b: {k: v for k, v in b.items() if "color" in k}
    assert colour_keys(out) == colour_keys(delta)
