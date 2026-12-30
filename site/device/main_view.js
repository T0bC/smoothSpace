/*
 main_view.js  --  smoothSpace v8ui entry file: messages, state, paint order

 WHAT   The spectrum display and its mouse / keyboard editing: grid, spectrum outline with cut areas and sidechain, range
        dimming, node weight curve with handles, range lines, gain chip, pointer readout and info icon.
        The engine publishes the data in the display and meta buffers; this file never computes audio results.
 WHY    This file keeps only what must be a v8ui global: message handlers, the state they set and the paint order.
        The logic is in modules (loaded with require, see loadModule):
          js/core/prims.js, axes.js        small drawing helpers, frequency text
          js/model/spectrum_reader.js      buffer values -> drawable arrays, change detection, display gain
          js/model/fft_columns.js          FFT bin magnitudes and per-bin engine tables -> one value per pixel column
          js/model/nodes.js                node weight formula
          js/view/theme.js                 canvas grey and fallback theme colours
          js/view/layout.js                pure position maps (used for mouse editing too)
          js/view/edit.js                  hit test, drags, double-click and keyboard rules, Info View texts
          js/view/grid_view.js, spectrum_view.js, curve_view.js, text_view.js, info_view.js
 MODULE LOADING: loadModule(sub, name) tries require("./<sub>/<name>"), then require("<name>"). If both fail: Console
        line "smoothSpace: could not load module <name>" and the view shows a red hint.
 COLOURS: canvas, grid and the spectrum data colours (frequency hues, Space violet, neutral grey) are fixed. UI colours
        are Live theme tokens asked from live.colors (`theme` -> outlet 0, replies `<token> r g b a`), with fallbacks
        until they arrive. A foreground too dark to read on the canvas (light theme) keeps the fallback.
 Messages (from the patch):
   buffers <metaName> <dispName> <viewName>  bind the buffers (disp: 1025 bins x reference, Smooth cut, Space cut,
                         ducking (Space in the total) in dB; view: FFT magnitudes, ch 1 main, ch 2 sidechain)
   <param> <value>       parameter echo in gen~ units (names = the Params of gen/fft_engine.genexpr and gen/io.genexpr);
                         names the view does not use are ignored
   selNode <1..6>        selected node
   viewOut <0|1>         1 = show the output spectrum instead of input and cuts (Delta wins)
   updateDot <0|1>       a newer release exists
   bang                  poll the buffers, repaint only if something changed (qmetro, ~30 fps); while the view is
                         hidden no buffer is read
   theme                 request the theme colours
 Outlet 0: colour token names for live.colors.  Outlet 1: `<param> <value>` set messages from editing (gen~ units,
 also `selNode <1..6>`); the value is applied to the view at once and the echo of the parameter changes nothing.
 Outlet 2: bang on a click on the info icon.
 Outlet 3: `mute <0|1>` for the display pfft~, sent when the view becomes hidden or visible again.
 HIDDEN VIEW  Max does not paint a hidden view, though bang keeps coming. A requested redraw that stays unpainted
        therefore means hidden; a redraw requested now and then keeps this check going while nothing changes.
 EDITING  Handle: press selects, drag = frequency / amount, Alt-click or double-click = Off. Range line: drag,
        double-click = reset. Empty display: double-click = next free node On. Keys (display focused): arrows =
        frequency / amount (Shift = 1/3 oct), Delete = Off.
*/

"use strict";

autowatch = 0;                  // no reload on file change: a reloaded script would hold default values
inlets = 1;
outlets = 4;

mgraphics.init();
mgraphics.relative_coords = 0;   // pixel coordinates, (0,0) top-left
mgraphics.autofill = 0;

var DEBUG = (typeof DEBUG_ON !== "undefined") ? DEBUG_ON : false;  // informational Console output (tests set DEBUG_ON); errors always print
var tag = "smoothSpace";        // prefix of every Console line

// ---------------------------------------------------------------- module loading
var loadedVia = [];         // loader patterns that worked (for the one info line)

// loadModule(sub, name): require() a module from the subfolder sub (e.g. "js/view"). Tries two path patterns in
// order; returns the module, or null (after one Console line) if all of them fail.
// "./sub/name" is verified in Live. "sub/name" (no ./) does not resolve and v8ui posts its own "could not find
// file" line for every failed require, which try/catch cannot hide.
function loadModule(sub, name) {
    var patterns = [
        ["./sub/name", function () { return require("./" + sub + "/" + name); }],
        ["bare name", function () { return require(name); }]
    ];
    var firstErr = null;
    for (var i = 0; i < patterns.length; i++) {
        try {
            var m = patterns[i][1]();
            if (m) {
                if (loadedVia.indexOf(patterns[i][0]) < 0) loadedVia.push(patterns[i][0]);
                return m;
            }
        } catch (e) {
            if (firstErr === null) firstErr = e;
        }
    }
    post(tag + ": could not load module " + name + " (" + firstErr + ")\n");
    return null;
}

var mTheme = loadModule("js/view", "theme.js");
var mPrims = loadModule("js/core", "prims.js");
var mAxes = loadModule("js/core", "axes.js");
var mReader = loadModule("js/model", "spectrum_reader.js");
var mFft = loadModule("js/model", "fft_columns.js");
var mNodes = loadModule("js/model", "nodes.js");
var mLayout = loadModule("js/view", "layout.js");
var mGridView = loadModule("js/view", "grid_view.js");
var mSpectrumView = loadModule("js/view", "spectrum_view.js");
var mCurveView = loadModule("js/view", "curve_view.js");
var mTextView = loadModule("js/view", "text_view.js");
var mInfoView = loadModule("js/view", "info_view.js");
var mEdit = loadModule("js/view", "edit.js");
var modulesOk = !!(mTheme && mPrims && mAxes && mReader && mFft && mNodes && mLayout && mGridView && mSpectrumView && mCurveView && mTextView && mInfoView && mEdit);
if (DEBUG && loadedVia.length > 0) post(tag + ": modules loaded via " + loadedVia.join(", ") + "\n");

// per-view objects made by the modules (null if a module is missing -> paint shows a hint)
var reader = modulesOk ? mReader.create() : null;
var columns = modulesOk ? mFft.create(mLayout) : null;
var gridView = modulesOk ? mGridView.create(mLayout, mPrims, mTheme.CANVAS) : null;
var spectrumView = modulesOk ? mSpectrumView.create(mLayout) : null;
var curveView = modulesOk ? mCurveView.create(mLayout, mNodes, mPrims, mTheme.CANVAS) : null;
var textView = modulesOk ? mTextView.create(mLayout, mAxes) : null;
var infoView = modulesOk ? mInfoView.create(mTheme.CANVAS) : null;
var editor = modulesOk ? mEdit.create(mLayout) : null;
var viewBox = (this && this.box) ? this.box : null;   // for the Info View text (`this` is undefined inside functions)

// ---------------------------------------------------------------- state
var NODE_COUNT = 6;                                        // EQ nodes, numbered from 1

// The parameters the picture or the editing reads, in gen~ units; the defaults are the gen~ Param defaults until the echoes arrive.
var params = {
    rangeLoHz: 20, rangeHiHz: 20000, deltaOn: 0, outGainDb: 0
};
(function () {
    var on = [1, 0, 0, 0, 0, 1], type = [0, 1, 1, 1, 1, 2], freq = [60, 200, 800, 3000, 8000, 16000], amt = [0, 0, 0, 0, 0, 0];
    for (var k = 1; k <= NODE_COUNT; k++) {
        params["n" + k + "On"] = on[k - 1];
        params["n" + k + "Type"] = type[k - 1];
        params["n" + k + "Freq"] = freq[k - 1];
        params["n" + k + "Amt"] = amt[k - 1];
        params["n" + k + "Width"] = 1;
    }
})();
var selectedNode = 1;       // selected node 1..6
var showOutput = 0;         // 1 = output spectrum view
var updateAvailable = 0;    // newer release exists

// Theme tokens asked from live.colors, their role and fallback
var TOKENS = ["live_value_arc", "live_control_selection", "live_control_fg", "live_control_fg_zombie", "live_record"];
var ROLES = { live_value_arc: "curve", live_control_selection: "accent", live_control_fg: "fg", live_control_fg_zombie: "dim", live_record: "record" };
var MIN_LUMA = { curve: 0.3, accent: 0.3, fg: 0.5, dim: 0.3, record: 0.2 };   // readable on the dark canvas
var shared = mTheme ? mTheme.FALLBACK : {};     // without the module nothing is painted in these colours
var FALLBACK = {
    curve: [0.31, 0.765, 0.851, 1], accent: shared.accent, fg: shared.fg, dim: shared.dim,
    record: [1, 0.333, 0.349, 1]
};
var colors = { curve: FALLBACK.curve, accent: FALLBACK.accent, fg: FALLBACK.fg, dim: FALLBACK.dim, record: FALLBACK.record };

var bufMeta = null, bufDisp = null, bufView = null;    // Buffer objects, null = not bound
var sampleRate = 48000;
var DISP_BINS = 1025, VIEW_BINS = 4096;                // frames of the display and view buffers
var META_RATE = 4;                                     // meta buffer frame of the sample rate (the last one read)
var lastMs = null;          // time of the last poll that read the buffers
var hover = null;           // {x, y} while the mouse is over the view, else null
var overIcon = false;       // pointer over the info icon
var activeRange = null;     // hovered or dragged range line: "lo", "hi" or null
var infoText = "";          // Info View text last set
var HIDE_POLLS = 8;         // polls without a paint after a redraw request = the view is hidden (about 0.25 s)
var PROBE_POLLS = 30;       // polls without a request until one is made anyway (about 1 s)
var asked = false;          // a redraw requested by bang() has not been painted yet
var missed = 0;             // polls since that request
var idle = 0;               // polls since the last request
var hidden = false;         // the view is not painted: no buffer reads, display FFT muted

// toArray(v): convert whatever peek() returns (number or array) into an array.
function toArray(v) {
    if (v === undefined || v === null) return [];
    return (typeof v === "number") ? [v] : v;
}

// buffers(metaName, dispName, viewName): bind the buffers (message from the patch, at loadbang).
function buffers(metaName, dispName, viewName) {
    try {
        bufMeta = new Buffer(metaName);
        bufDisp = new Buffer(dispName);
        if (DEBUG) post(tag + ": bound buffers " + metaName + " " + dispName + " (frames=" + bufDisp.framecount() + ")\n");
    } catch (e) {
        post(tag + ": buffers() failed: " + e + "\n");
        bufMeta = null;
        bufDisp = null;
    }
    bufView = null;
    if (viewName !== undefined) {
        try { bufView = new Buffer(viewName); }
        catch (e) { post(tag + ": buffers() failed: " + e + "\n"); }
    }
    mgraphics.redraw();
}

// theme(): ask live.colors for the theme tokens (the replies arrive in anything()).
function theme() {
    for (var i = 0; i < TOKENS.length; i++) outlet(0, TOKENS[i]);
}

// anything(): `<token> r g b a` from live.colors, or a parameter echo `<name> <value>`.
function anything() {
    if (arguments.length >= 4 && TOKENS.indexOf(messagename) >= 0) {
        var role = ROLES[messagename];
        var c = [Number(arguments[0]), Number(arguments[1]), Number(arguments[2]), Number(arguments[3])];
        colors[role] = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] >= MIN_LUMA[role]) ? c : FALLBACK[role];
        mgraphics.redraw();
    } else if (arguments.length === 1 && params.hasOwnProperty(messagename)) {
        var v = Number(arguments[0]);
        if (v !== params[messagename]) {
            params[messagename] = v;
            mgraphics.redraw();
        }
    }
}

// selNode(n): select a node 1..6.
function selNode(n) {
    n = Math.max(1, Math.min(NODE_COUNT, Math.round(Number(n))));
    if (n !== selectedNode) { selectedNode = n; mgraphics.redraw(); }
}

// viewOut(v): output spectrum view on / off.
function viewOut(v) {
    v = Number(v) ? 1 : 0;
    if (v !== showOutput) { showOutput = v; mgraphics.redraw(); }
}

// updateDot(v): a newer release exists (1) or not (0).
function updateDot(v) {
    v = Number(v) ? 1 : 0;
    if (v !== updateAvailable) { updateAvailable = v; mgraphics.redraw(); }
}

// bang(): one poll. Decides from the unpainted polls whether the view is hidden (and mutes / unmutes the display FFT
// on a change), reads the buffers if it is not, and requests a redraw on a visible change or as the periodic probe.
// Polls are counted, not timed, so a changed system clock does not matter.
function bang() {
    if (!modulesOk || !bufMeta || !bufDisp) return;
    if (asked) missed++;
    var was = hidden;
    hidden = missed >= HIDE_POLLS;
    if (hidden !== was) outlet(3, "mute", hidden ? 1 : 0);
    var changed = !hidden && readBuffers(was);
    if (changed || ++idle >= PROBE_POLLS) { asked = true; idle = 0; mgraphics.redraw(); }
}

// readBuffers(resumed): read the buffers once; true if the reader or the columns report a visible change.
// resumed = first read after a hidden time: the longer time step settles the display gain and the columns at once.
function readBuffers(resumed) {
    var now = Date.now();
    var first = lastMs === null;
    var dt = first ? 0 : Math.max(0, Math.min(resumed ? 10 : 1, (now - lastMs) / 1000));    // the clock can be set back
    lastMs = now;
    var meta = toArray(bufMeta.peek(1, 0, META_RATE + 1));
    if (meta[META_RATE] > 0) sampleRate = meta[META_RATE];
    var disp = [1, 2, 3, 4].map(function (ch) { return toArray(bufDisp.peek(ch, 0, DISP_BINS)); });
    var changed = reader.update(disp, meta, dt);
    if (bufView) {
        var sc = reader.hasSidechain ? toArray(bufView.peek(2, 0, VIEW_BINS)) : null;   // no signal: no read
        // the first frame shows the spectrum at once instead of rising from the floor
        if (columns.update(toArray(bufView.peek(1, 0, VIEW_BINS)), sc, sampleRate, Math.round(mgraphics.size[0]), first ? 1 : dt)) changed = true;
    }
    return changed;
}
readBuffers.local = 1;

// overlays(): where the info icon and the gain chip are, for the hit test
function overlays() {
    var w = mgraphics.size[0], h = mgraphics.size[1];
    return {
        icon: function (x, y) { return infoView.hit(x, y, w, h); },
        chip: function (x, y) { return textView.chipHit(x, y); }
    };
}

// under(x, y): the element under the pointer
function under(x, y) { return editor.hit(x, y, mgraphics.size[0], mgraphics.size[1], params, selectedNode, overlays()); }

// setTip(hit): Info View text of the hovered element, sent only when it changes
function setTip(hit) {
    var text = mEdit.describe(hit, params);
    if (text === infoText) return;
    infoText = text;
    if (viewBox) viewBox.message("annotation", text);
}

// apply(msgs): show each change at once and send it out of outlet 1 (`<name> <value>`)
function apply(msgs) {
    for (var i = 0; i < msgs.length; i++) {
        var name = msgs[i][0], v = msgs[i][1];
        if (name === "selNode") selectedNode = v;
        else params[name] = v;
        outlet(1, name, v);
    }
    if (msgs.length) mgraphics.redraw();
}

// onidle(x, y): mouse moves over the view without a button -> pointer readout, highlight and Info View text.
function onidle(x, y) {
    hover = { x: x, y: y };
    if (modulesOk) {
        var h = under(x, y);
        overIcon = h.kind === "icon";
        activeRange = h.kind === "range" ? h.which : null;
        setTip(h);
    }
    mgraphics.redraw();
}

// onidleout(): mouse left the view -> hide the readout and the highlight.
function onidleout() {
    hover = null;
    overIcon = false;
    activeRange = null;
    mgraphics.redraw();
}

// onclick(x, y, button, cmdKey, shift, caps, altKey): press on the info icon (outlet 2), a handle or a range line.
function onclick(x, y, button, cmdKey, shift, caps, altKey) {
    if (!button || !modulesOk) return;
    var h = under(x, y);
    if (h.kind === "icon") { outlet(2, "bang"); return; }
    apply(editor.press(x, y, mgraphics.size[0], mgraphics.size[1], params, selectedNode, overlays(), !!altKey));
    var t = editor.target();
    activeRange = (t && t.kind === "range") ? t.which : null;
    mgraphics.redraw();
}
onclick.local = 1;

// ondrag(x, y, button): mouse moves with a button held, button 0 = release.
function ondrag(x, y, button) {
    hover = { x: x, y: y };
    if (modulesOk) {
        if (button) apply(editor.drag(x, y, mgraphics.size[0], mgraphics.size[1], params));
        else editor.release();
    }
    mgraphics.redraw();
}
ondrag.local = 1;

// ondblclick(x, y, button, cmdKey, shift, caps, altKey): handle off, range line reset or new node.
function ondblclick(x, y, button, cmdKey, shift, caps, altKey) {
    if (!modulesOk) return;
    apply(editor.dblclick(x, y, mgraphics.size[0], mgraphics.size[1], params, selectedNode, overlays(), !!altKey));
    activeRange = null;
    mgraphics.redraw();
}
ondblclick.local = 1;

// onkeydown(keycode, textchar, updown, cmdKey, shift): keys while the display has the focus. Returns 1 for the
// editing keys, so Live does not act on them as well (Delete), else 0. Command combinations stay with Live.
function onkeydown(keycode, textchar, updown, cmdKey, shift) {
    var name = (modulesOk && !cmdKey) ? mEdit.keyName(keycode, textchar) : null;
    if (!name) return 0;
    apply(editor.key(name, !!shift, params, selectedNode));
    return 1;
}
onkeydown.local = 1;

// onresize(w, h): repaint when the device is resized.
function onresize(w, h) {
    mgraphics.redraw();
}
onresize.local = 1;

// ---------------------------------------------------------------- painting
// paint(): all layers bottom to top. A module that failed to load -> hint only.
function paint() {
    asked = false; missed = 0;                  // the view is visible; the next bang resumes if it was hidden
    if (!modulesOk) { paintBroken(); return; }
    var g = mgraphics, W = g.size[0], H = g.size[1];
    var hasData = reader.valid;
    gridView.drawGrid(g, W, H);
    if (hasData && columns.main.length === Math.round(W)) {
        var mode = mSpectrumView.viewMode(params.deltaOn > 0.5, showOutput);
        spectrumView.draw(g, Math.round(W), H, reader, columns, sampleRate, mode, params.outGainDb, colors.curve);
    }
    curveView.drawDim(g, W, H, params);
    curveView.draw(g, W, H, params, selectedNode, colors, activeRange);
    gridView.drawLabels(g, W, H, colors);
    if (hasData) textView.drawStatus(g, W, H, reader, colors);
    else textView.hide();
    if (hover && !overIcon) textView.drawHover(g, W, H, reader, hover, colors, hasData, spectrumView.cutAt(hover.x));
    infoView.draw(g, W, H, overIcon, updateAvailable, colors);
}

// paintBroken(): a module could not be loaded -> background (canvas grey, black without theme.js) + a hint (details
// are in the Console).
function paintBroken() {
    var w = mgraphics.size[0], h = mgraphics.size[1];
    var grey = mTheme ? mTheme.CANVAS : 0;
    mgraphics.set_source_rgba(grey, grey, grey, 1);
    mgraphics.rectangle(0, 0, w, h);
    mgraphics.fill();
    mgraphics.select_font_face("Ableton Sans Medium Regular");
    mgraphics.set_font_size(10);
    mgraphics.set_source_rgba(1, 0.4, 0.4, 1);
    mgraphics.move_to(8, 16);
    mgraphics.show_text(tag + ": module load failed - see Max Console");
}
