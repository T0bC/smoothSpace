# src/patch — the device patch, split by concern

`smotheSpace.amxd` is a Max patch (JSON) with a small binary header. This folder is that patch, split into
files you can read, diff and grep. `python3 tools/amxd.py pack` merges it back into the device;
`python3 tools/amxd.py unpack` splits the device into it again (only needed after saving in the Max editor).
Both refuse to overwrite changes made on the other side since the last run (`--force` overrides);
`python3 tools/amxd.py check` says which of the two to run.

## Max basics in 30 seconds

- A patch is a list of **boxes** (objects like `metro 50`, UI controls, comments) and **patchlines**
  (wires from an outlet of one box to an inlet of another).
- Every box has an **id** like `obj-91`. Max assigns it when the box is created. It has **no meaning**:
  it is just how patchlines name their ends. `obj-22:0 -> obj-23:0` = outlet 0 of `obj-22` into inlet 0 of
  `obj-23`.
- Boxes that are scripted or are UI controls also have a **varname** (`mainView`, `smoothAmt`, `n1Freq`).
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
| `audio_io` | `plugin~ 1 2 3 4` (main L / R + sidechain L / R) -> gen~ inlets 1..4; main and sidechain L / R -> the engine pfft~ and the display pfft~; `plugout~` plays gen~ outlets 1 / 2 (3 boxes) |
| `dsp_gen` | the outer `gen~` box (6 in, 2 out: main L / R, sidechain L / R, pfft~ L / R; code in `gen/io.genexpr`: output gain, input peaks and sample rate into `---meta`), `receive ---param` -> `route outGainDb` -> `prepend outGainDb` (its only Param from the bus), and the **Delta** toggle -> `prepend deltaOn` -> `send ---param` |
| `buffers` | `buffer~ ---meta` (16 x 1), `---fftdisp` (1025 x 4: reference, Smooth cut, Space cut, ducking; written by the gen~ in pfft~), `---viewfft` (4096 x 2) and the setup. `loadbang` -> `t b b b b b b` (`dispBuf ---fftdisp`, `meta ---meta`, `metaBuf ---meta`, `buffers ---meta ---fftdisp ---viewfft`, `theme`, redraw `qmetro`). `metaBuf` / `dispBuf` go to `send ---engine` (read by the pfft~ file), `metaBuf` also to the outer gen~. `live.thisdevice` -> `t b b`: first the two buffer names again, then `outputvalue` to every DSP parameter control, so the engine gets all current values, and a bang to `dspstate~` and the `ready` message (section `latency`) |
| `main_view` | `v8ui main_view.js` (display, 360 x 125; outlet 0 colour tokens, 1 -> `send ---set`, 2 = info icon click -> ABOUT, 3 = `mute <0\|1>` to the display `pfft~` while the view is hidden) and `v8ui node_strip.js` (node cells + readout, 360 x 32; outlets 0 colour tokens, 1 -> `send ---set`); each with `receive ---param` / `---view` and its own `live.colors` (bang outlet re-sends `theme`); the display's `qmetro 33` |
| `sidechain_routing` | `live.thisdevice` (Live API ready) -> `t b b b b` fans the ready bang out (ui_dim colours, node knobs, update check, sc_routing.js); `js sc_routing.js` (outlet 2 `scOn` -> ui_dim) + the two hidden enum params **SC From** / **SC Tap** (audio sidechain only) |
| `about` | `js about_link.js` (info icon click -> URL -> `; max launchbrowser $1`; `updateDot` -> mainView), `js update_check.js` with its `check` message and `qmetro 2000` -> `poll` |
| `ui_dim` | `js ui_dim.js` (`receive ---param` / `---view`, `scOn`, device on-off, colours in, `script sendbox` out), `live.colors`, `thispatcher` |
| `latency` | `js latency.js` (reports the FFT latency, 2048 - signal vector size, to Live and writes meta frame 8; 1984 until the size is known; the latency attribute only after the `ready` message from `live.thisdevice`, Live refuses it earlier); `dspstate~` -> `prepend vector` -> latency.js (outlet 2 = signal vector size; asked when the device is ready, also reports when audio turns on); `meta ---meta` message; `pfft~ smothe_engine_fft~ 2048 4 0 1` (full spectrum; inlets main L, main R, sidechain L, sidechain R, straight from `plugin~`; outlets L / R -> outer gen~ inlets 5 / 6). `smothe_engine_fft~.maxpat` (device root) holds the gen~ with `gen/fft_engine.genexpr`, written into it by `tools/amxd.py pack` (`genpatchers` in project.json); it receives `---param` (without `outGainDb`) and `---engine`. |
| `params` | the global parameters (live.numbox) and the view state (**Selected Node**) with their echo chains, and the `receive ---set` route for Range Low / High, view state and Delta |
| `nodes` | On / Type / Freq / Amount / Q of the six nodes with their echo chains and one `receive ---set` route per node; the dials' places, `js node_select.js` + `thispatcher` show the selected node's three |
| `labels` | static texts and separator lines: knob names, group headers and names of the control column |
| `view_fft` | display only: `pfft~ smothe_view_fft~ 8192 4` (inlets main L, main R, sidechain L, sidechain R, straight from `plugin~`); no audio output. `smothe_view_fft~.maxpat` (device root) holds the gen~ with `gen/view_power.genexpr`, written into it by `tools/amxd.py pack` (`genpatchers` in project.json); it writes per bin the root of the mean power of left and right into `---viewfft` |

## Parameter buses

- `---param`: `<gen~ Param name> <value in gen~ units>` from every DSP parameter (percent times 0.01). Received by the gen~ in pfft~,
  the outer gen~ (`outGainDb` only), `main_view`, `node_strip` and `ui_dim`.
- `---view`: `selNode <1..6>`. Received by `main_view` only (gen~ has no such Params).
- `---set`: the same names and units, sent by the view; routed back into the matching control (percent times 100),
  which then echoes through `---param` / `---view`.

Scripting names of the parameter boxes equal the names used on the buses, except the node Q dials (`n<k>Q`, bus name `n<k>Width`)
and Space Width (`spaceWidthAmt`, bus name `spaceWidthOct`).

## Parameters

Live parameters (every box with a longname must be in `parameters.json`; n = 1..6):

| Longname | Box | Range, default |
|---|---|---|
| `Smooth` | live.numbox | -100..100 %, 50 |
| `Spread` | live.numbox | 0.25..3 oct, 1 |
| `Focus` | live.numbox | 0..100 %, 50 |
| `Attack`, `Space Attack` | live.numbox | 0.5..500 ms (exponent 4), 5 / 10 |
| `Release`, `Space Release` | live.numbox | 10..5000 ms (exponent 4), 120 / 100 |
| `Space` | live.numbox | 0..100 %, 50 |
| `Space Focus` | live.numbox | 0..100 %, 66 (sends `spaceLoDb` = 18 + 30 (1 - f), `spaceHiDb` = 12 + 12 (1 - f), f = value / 100) |
| `Space Width` | live.numbox | 0..100 %, 0 (sends `spaceWidthOct` = value / 400: reach to each side of a sidechain peak, octaves) |
| `Max Cut` / `Max Boost` | live.numbox | 1..24 dB, 12 / 0..12 dB, 6 |
| `Range Low` / `Range High` | live.numbox (never shown) | 20..20000 Hz (exponent 5), 20 / 20000 (limit both cuts; Space also takes the sidechain's loudest level and silence gate from inside them) |
| `Mix` / `Output` | live.numbox | 0..200 %, 100 / -12..12 dB, 0 |
| `Delta` | live.text toggle (section `dsp_gen`) | Off / On, Off |
| `n On` | live.text toggle | Off / On; nodes 1 and 6 On |
| `n Type` | live.menu | Low Shelf / Bell / High Shelf; 1 Low Shelf, 6 High Shelf, else Bell |
| `n Freq` | live.dial | 20..20000 Hz (exponent 5), 60, 200, 800, 3000, 8000, 16000 |
| `n Amount` | live.dial | -100..100 %, 0 |
| `n Q` | live.dial | 0.27..5.7 (exponent 2.5), 1.4142; `expr` converts to / from `n<k>Width` in octaves on `---param` / `---set` |
| `Selected Node` | live.numbox | view state: stored with the set, not automatable, no undo step, deferred; 1 |
| `SC From`, `SC Tap` | live.menu (hidden from automation) | filled by `sc_routing.js`, not in a bank |

Banks: Main (Smooth, Spread, Focus, Space, Space Width, Space Focus, Mix, Output), Times + Limits (the four times,
Max Cut / Boost, Range Low / High), Nodes 1-2, Nodes 3-4, Nodes 5-6, Types (the six types, Delta). Short names equal the
longnames, except `Output View` ("Out"), so no two automatable parameters share one.

## Adding to the template

1. New box: put its `{"box": ...}` line into the right section file, its id into `sections.json`
   (`python3 tools/patch.py next-id`). Copy boxes from `templates/*.json` or from a Max-saved device, never write Max JSON by hand.
2. New Live parameter: add it to `parameters.json` (and to a bank).
3. New concern: add a `NN_<name>.json` file and a `sections.json` entry; the order of the keys is the file number.
4. `python3 tools/amxd.py pack`, then `check`, `lint`, `python3 tools/run_tests.py`.
