# pfft~ read-time probe kit (not wired into the device)

Measures when a pfft~ frame reads a buffer value written by gen~, relative to the frame's first input sample.
gen~ writes a 64-sample gain pulse every 4160 samples into `---probe`; `smothe_probe~.maxpat` turns the read value into
one bin-64 burst per frame; gen~ out2 marks each pulse start. `../analyze_probe.py` finds the read window.

Re-apply: `git apply test/probe/kit/probe_wiring.patch`, copy `probe.genexpr` to `gen/lib/`, `smothe_probe~.maxpat` to
the device root, `10_probe.json` to `src/patch/sections/`, `test_smothe_probe.py.kit` to `test/gen/test_smothe_probe.py`;
pack. Record the soloed track with MCP `record_section`, run
`conda run -n m4l-dev python test/probe/analyze_probe.py <wav>`. Remove by `git checkout` of the patched files + deleting the copies.
