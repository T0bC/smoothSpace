"""
Fixture stand-in for tools/amxd.py: runs the real tool's source with this folder as project root.

The include expansion reads "instances" from the project.json next to the tool's parent folder, so the fixture
needs its own entry point; executing the real source here avoids a second copy of the code.
"""
from pathlib import Path

_SOURCE = Path(__file__).resolve().parents[5] / "tools" / "amxd.py"
exec(compile(_SOURCE.read_text(), str(_SOURCE), "exec"), globals())
