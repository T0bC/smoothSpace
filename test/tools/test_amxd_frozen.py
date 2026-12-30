"""tools/amxd.py check-frozen must name everything that makes a frozen release copy wrong, pass a good one and never
write. Every test runs in a throwaway copy of the project with a container built from the copy's own files."""
import json
import struct

import pytest

from test_amxd_safety import DEVICE, ENGINE, ROOT, copy_project, ok, refused

from amxd import iter_boxes, read_amxd  # noqa: E402  (tools/ is on the path through test_amxd_safety)

RELEASE = "release.amxd"
MODULES = ["js/view/strip_view.js", "js/model/spectrum_reader.js", "js/view/info_view.js", "js/view/curve_view.js",
           "js/view/edit.js", "js/view/text_view.js", "js/view/grid_view.js", "js/view/layout.js",
           "js/view/spectrum_view.js", "js/model/fft_columns.js", "js/model/nodes.js", "js/core/prims.js",
           "js/core/axes.js", "js/view/theme.js"]
SC_SECTION = "src/patch/sections/05_sidechain_routing.json"


@pytest.fixture
def proj(tmp_path):
    """A writable copy of the project."""
    dst = tmp_path / "p"
    copy_project(ROOT, dst)
    return dst


def main_patch(root):
    """Patch dict of the packed device of the copy."""
    return json.loads(read_amxd(root / DEVICE)[2])


def embedded(root, patch=None):
    """{embedded name: bytes} of a good freeze of the copy; the main patch is re-dumped with other formatting."""
    files = {DEVICE: (json.dumps(patch or main_patch(root), indent="\t") + "\n").encode() + b"\x00"}
    for pattern in ("*.js", "*.svg", "*.maxpat"):
        for f in sorted(root.glob(pattern)):
            files[f.name] = f.read_bytes()
    for rel in MODULES:
        files[rel.rsplit("/", 1)[1]] = (root / rel).read_bytes()
    return files


def field(tag, value):
    """One tag / size / value record (size includes the 8 header bytes)."""
    return tag + struct.pack(">I", len(value) + 8) + value


def container(files):
    """The mx@c payload: header, the file bytes, then the directory."""
    body, entries = b"", b""
    for name, data in files.items():
        raw = name.encode() + b"\x00"
        raw += b"\x00" * (-len(raw) % 4)
        entries += field(b"dire", field(b"type", b"TEXT") + field(b"fnam", raw)
                         + field(b"sz32", struct.pack(">I", len(data)))
                         + field(b"of32", struct.pack(">I", 16 + len(body))) + field(b"vers", bytes(4)))
        body += data
    return b"mx@c" + struct.pack(">III", 16, 0, 16 + len(body)) + body + field(b"dlst", entries)


def freeze(root, payload):
    """Write payload as a frozen device file into the copy."""
    head = b"ampf" + struct.pack("<I", 4) + b"aaaa" + b"meta" + struct.pack("<II", 4, 7)
    (root / RELEASE).write_bytes(head + b"ptch" + struct.pack("<I", len(payload)) + payload)


def problems(root, files):
    """Freeze `files`, expect check-frozen to fail, return its output."""
    freeze(root, container(files))
    return refused(root, "check-frozen", RELEASE)


def snapshot(root):
    """{path: bytes} of every file of the copy (Python's caches left out)."""
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def find(patch, box_id):
    """The box with this id."""
    return next(b for _, b in iter_boxes(patch["patcher"]) if b["id"] == box_id)


def set_items(patch, items):
    """Give the SC From menu (obj-32) these items."""
    find(patch, "obj-32")["saved_attribute_attributes"]["valueof"]["parameter_enum"] = items


def test_good_file_passes_and_nothing_is_written(proj):
    freeze(proj, container(embedded(proj)))
    before = snapshot(proj)
    assert "check-frozen ok" in ok(proj, "check-frozen", RELEASE)
    assert snapshot(proj) == before


def test_leftover_track_names_are_only_noted(proj):
    patch = main_patch(proj)
    set_items(patch, ["My Vocal", "Kick Bus"])
    freeze(proj, container(embedded(proj, patch)))
    out = ok(proj, "check-frozen", RELEASE)
    assert "note: runtime menu 'SC From' holds [\"My Vocal\", \"Kick Bus\"] (refilled when the device loads)" in out
    assert "check-frozen ok" in out and "clear" not in out and "SC Tap" not in out


def test_note_is_printed_but_not_counted_beside_a_real_problem(proj):
    patch = main_patch(proj)
    set_items(patch, ["My Vocal", "Kick Bus"])
    find(patch, "obj-22")["annotation"] = "old text"
    out = problems(proj, embedded(proj, patch))
    assert "note: runtime menu 'SC From' holds" in out and "My Vocal" in out
    assert "obj-22" in out and "1 problem(s)" in out


def test_menu_missing_from_the_frozen_patch(proj):
    patch = main_patch(proj)
    find(patch, "obj-34")["saved_attribute_attributes"]["valueof"]["parameter_longname"] = "Other"
    assert "runtime menu 'SC Tap' is not in the frozen patch" in problems(proj, embedded(proj, patch))


def test_stale_annotation(proj):
    patch = main_patch(proj)
    find(patch, "obj-22")["annotation"] = "old text"
    out = problems(proj, embedded(proj, patch))
    assert "obj-22" in out and "annotation" in out


def test_saved_by_max_differences_are_accepted(proj):
    patch = main_patch(proj)
    message = next(b for _, b in iter_boxes(patch["patcher"]) if b.get("text", "").startswith("; max"))
    message["text"] = message["text"].replace("; max", ";max")
    message["patching_rect"] = [1.0, 2.0, 3.0, 4.0]
    code = next(b for _, b in iter_boxes(patch["patcher"]) if b["maxclass"] == "codebox")
    code["code"] = code["code"].replace("\r\n", "\n").replace("\n", "\r\n")
    del find(patch, "obj-22")["textfile"]["autowatch"]
    freeze(proj, container(embedded(proj, patch)))
    assert "check-frozen ok" in ok(proj, "check-frozen", RELEASE)


def test_changed_module_in_js(proj):
    files = embedded(proj)
    with (proj / "js/view/edit.js").open("a") as f:
        f.write("// newer\n")
    assert "edit.js" in problems(proj, files)


def test_maxpat_is_compared_parsed(proj):
    files = embedded(proj)
    patch = json.loads(files[ENGINE])
    files[ENGINE] = json.dumps(patch, indent=1).encode()
    freeze(proj, container(files))
    ok(proj, "check-frozen", RELEASE)
    patch["patcher"]["boxes"].pop()
    files[ENGINE] = json.dumps(patch, indent=1).encode()
    assert ENGINE in problems(proj, files)


def test_missing_module_and_unknown_file_are_both_reported(proj):
    files = embedded(proj)
    del files["axes.js"]
    files["stray.js"] = b"x\n"
    out = problems(proj, files)
    assert "axes.js" in out and "stray.js" in out


def test_missing_main_patch(proj):
    files = embedded(proj)
    del files[DEVICE]
    assert "main patch" in problems(proj, files)


def test_missing_box_and_line(proj):
    patch = main_patch(proj)
    lines = patch["patcher"]["lines"]
    gone = lines.pop(0)["patchline"]
    patch["patcher"]["boxes"] = [w for w in patch["patcher"]["boxes"] if w["box"]["id"] != "obj-33"]
    out = problems(proj, embedded(proj, patch))
    assert "box obj-33 is missing" in out
    assert f"{gone['source'][0]}:{gone['source'][1]} -> {gone['destination'][0]}" in out


def test_extra_box(proj):
    patch = main_patch(proj)
    patch["patcher"]["boxes"].append({"box": {"id": "obj-9999", "maxclass": "comment"}})
    assert "extra box obj-9999" in problems(proj, embedded(proj, patch))


def test_unfrozen_device(proj):
    assert "not a frozen device" in refused(proj, "check-frozen", DEVICE)


def test_other_commands_point_to_check_frozen(proj):
    freeze(proj, container(embedded(proj)))
    assert "check-frozen" in refused(proj, "roundtrip", RELEASE)


def cut_directory(payload):
    """The directory's last bytes are gone (the outer length matches)."""
    return payload[:-20]


def zero_entry(payload):
    """The first directory entry claims size 0."""
    at = payload.index(b"dire") + 4
    return payload[:at] + bytes(4) + payload[at + 4:]


def bad_offset(payload):
    """The first file claims to start behind the end."""
    at = payload.index(b"of32") + 8
    return payload[:at] + b"\xff\xff\xff\x00" + payload[at + 4:]


def bad_directory_offset(payload):
    """The header points behind the end."""
    return payload[:12] + b"\xff\xff\xff\x00" + payload[16:]


@pytest.mark.parametrize("damage", [cut_directory, zero_entry, bad_offset, bad_directory_offset,
                                    lambda p: p[:10]])
def test_broken_container(proj, damage):
    freeze(proj, damage(container(embedded(proj))))
    assert "broken frozen file" in refused(proj, "check-frozen", RELEASE)


@pytest.mark.parametrize("keep", [0, 20, 5000])
def test_truncated_file(proj, keep):
    freeze(proj, container(embedded(proj)))
    path = proj / RELEASE
    path.write_bytes(path.read_bytes()[:keep])
    out = refused(proj, "check-frozen", RELEASE)
    assert "broken frozen file" in out or "not a frozen device" in out
