# src/patch — the device patch, split by concern

`smotheSpace.amxd` is a Max patch (JSON) with a small binary header. This folder is that patch, split into
files you can read, diff and grep. `python3 tools/amxd.py pack` merges it back into the device;
`python3 tools/amxd.py unpack` splits the device into it again (only needed after saving in the Max editor).

## Max basics in 30 seconds

- A patch is a list of **boxes** (objects like `metro 50`, UI controls, comments) and **patchlines**
  (wires from an outlet of one box to an inlet of another).
- Every box has an **id** like `obj-91`. Max assigns it when the box is created. It has **no meaning**:
  it is just how patchlines name their ends. `obj-22:0 -> obj-23:0` = outlet 0 of `obj-22` into inlet 0 of
  `obj-23`.
- Boxes that are scripted or are UI controls also have a **varname** (`mainView`, `Enable`, `exampleDial`).
  That is the readable name; use it where you can.
- To find out what an id is, don't search the files by hand:

```sh
python3 tools/patch.py show obj-91       # section + full box JSON (also: show scopeView)
python3 tools/patch.py wires obj-91      # what goes in and out, with the box at the other end
python3 tools/patch.py find "prepend"    # boxes containing a text
python3 tools/patch.py section           # all sections with box / line counts
python3 tools/patch.py section buffers   # the boxes and lines of one section
python3 tools/patch.py next-id           # free id for a new box
```

## Files

| File | What it is | Edit it? |
|---|---|---|
| `sections/NN_<name>.json` | the boxes and patchlines of one concern, **one per line** (a box = one grep hit). A patchline sits in the section of its **source** box. Each section starts with a Max comment box that says what it does. | **yes** — this is where patch changes happen |
| `sections.json` | manifest: which box id belongs to which section. Section order = file number `NN`. | yes, when you add / move / delete a box |
| `order.json` | **generated** by `unpack`: the box order (= z-order, which box is drawn on top) and the patchline order of the device, so `pack` rebuilds it byte for byte. | **no** — new boxes / lines need no entry, deleted ones are ignored |
| `patcher.json` | patcher-level settings (window size, latency, fonts, ...). `"@sections"` / `"@parameters.json"` mark where boxes, lines and the parameter table are put back. | rarely |
| `parameters.json` | Live parameter table (box id -> parameter names) and `parameterbanks` (Push / control surface pages). | when you add a Live parameter |

The `"_about"` key at the top of `sections.json` and `order.json` is a note for readers; the tools ignore it.

## Sections

| Section | Concern |
|---|---|
| `audio_io` | `plugin~ 1 2 3 4` (main L / R + sidechain L / R) -> gen~ inlets 1..4 and main L / R -> the pfft~ boxes; `plugout~` plays gen~ outlets 1 / 2 (3 boxes) |
| `dsp_gen` | the `gen~` box (6 in, 2 out: main L / R, sidechain L / R, pfft~ L / R) + the **Delta** toggle (live.text) -> `prepend deltaOn` -> gen~ (no presentation rect yet); its code lives in `gen/main.genexpr` (the codebox only holds `// @include gen/main.genexpr`); analysis + control (bands, notches), output gain on the pfft~ audio, peak meters into `---meta`, spectrum into `---spec`, gains + notch slots into `---gains`, per-bin notch depth into `---notchdb` |
| `buffers` | `buffer~ ---meta` (16 x 1), `---spec` (360 x 1), `---gains` (66 x 2), `---binmap` (1024 x 2), `---notchdb` (1024 x 1) and the load-time setup: `loadbang` -> one `t b b b b b b b b b` fixes the order (first `notchBuf ---notchdb`, `binmapBuf ---binmap`, `gainsBuf ---gains` and `specBuf ---spec` to gen~, then 1 `meta ---meta` to latency.js, 2 `metaBuf ---meta` to gen~, 3 `buffers ---meta` to the view, 4 `theme` to the view, 5 start the redraw `qmetro`) |
| `main_view` | `v8ui main_view.js` (presentation 300 x 150), its `qmetro 33` redraw timer, `live.colors` (theme tokens; its bang outlet re-sends `theme`) |
| `sidechain_routing` | `live.thisdevice` (Live API ready) -> `t b b b b b` fans the ready bang out (ui_dim colours, info icon, update dot, update check, sc_routing.js); `js sc_routing.js` + the two hidden enum params **SC From** / **SC Tap** (audio sidechain only) + a "Sidechain" label |
| `about` | `v8ui info_icon.js` (varname `infoIcon`) + `v8ui update_dot.js` + 2 `live.colors`, `route open` -> `; max launchbrowser $1`, `js update_check.js` with its `check` message and `qmetro 2000` -> `poll` |
| `ui_dim` | the real parameters **Enable** (live.text toggle, outputmode 1) and **Example** (`live.dial`, varname `exampleDial`), `js ui_dim.js` (Enable / device on-off / colours in, `script sendbox` out), `live.colors`, `thispatcher` |
| `latency` | `js latency.js` (reports the fixed FFT latency 1984 to Live, meta frame 8, mutes the two TEMP CPU-test pfft~) with its `meta ---meta` message; `pfft~ smothe_fft~ 2048 4` (the audio path: per-bin gain from `---binmap` + `---gains`, see `smothe_fft~.maxpat`) -> gen~ inlets 5 / 6 |
| `cpu_test` | TEMP, removed before release: the **CPU Test** menu (Off, FFT 4096, FFT 4096+1024 as extra load on top of the audio pfft~), `pfft~ smothe_fft~ 4096 4` and `1024 4`, outputs through `*~ 0` into `plugout~` |

## Parameters

Live parameters (every box with a longname must be in `parameters.json`):

| Longname | Box | Type | Notes |
|---|---|---|---|
| `Enable` | live.text toggle | enum Off / On, initial Off | bank `Main` slot 1 |
| `Example` | live.dial `exampleDial` | float 0..100 %, initial 50, modulation Bipolar | bank `Main` slot 2; dimmed while Enable / device is off |
| `Delta` | live.text toggle `Delta` (section `dsp_gen`) | enum Off / On, initial Off | bank `Main` slot 3; no presentation rect yet |
| `CPU Test` | live.menu `cpuTestMenu` (stored only) | enum Off / FFT 4096 / FFT 4096+1024, TEMP | not in a bank |
| `SC From`, `SC Tap` | live.menu (hidden from automation) | enum, filled by `sc_routing.js` | not in a bank |

One parameter bank `Main` (Enable, Example; the rest `-`).

## Adding to the template

1. New box: put its `{"box": ...}` line into the right section file, its id into `sections.json`
   (`python3 tools/patch.py next-id`). Copy boxes from `templates/*.json` or from a Max-saved device, never write Max JSON by hand.
2. New Live parameter: add it to `parameters.json` (and to a bank).
3. New concern: add a `NN_<name>.json` file and a `sections.json` entry; the order of the keys is the file number.
4. `python3 tools/amxd.py pack`, then `check`, `lint`, `python3 tools/run_tests.py`.
