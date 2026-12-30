"""The device file is up to date: what pack would write now is what smoothSpace.amxd holds, so a source change that was
never packed makes the normal test run fail."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from amxd import DEFAULT_AMXD, build_text, merge_patch, read_amxd  # noqa: E402


def test_the_packed_device_matches_the_source():
    packed = read_amxd(DEFAULT_AMXD)[2]
    assert build_text(merge_patch()) == packed, "smoothSpace.amxd is out of date: python3 tools/amxd.py check says what to do"
