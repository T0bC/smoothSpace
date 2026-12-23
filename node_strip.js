/*
 node_strip.js  --  smotheSpace v8ui entry file of the node strip: messages, state, clicks

 WHAT   One row of six node cells (select, On, type) and a readout line for the selected node, below the display.
        Clicks send parameter set messages; the drawing and hit test are in js/view/strip_view.js.
 WHY    The On and Type switches are real Live parameters, so the strip only shows their echoes and asks the patch
        to set them.
 Messages (from the patch):
   <param> <value>   parameter echo in gen~ units (n1On .. n6Width); other names are ignored
   selNode <1..6>    selected node
   theme             request the theme colours
   <token> r g b a   colour reply of live.colors
 Outlet 0: colour token names for live.colors.
 Outlet 1: `<name> <value>`: `selNode k`, `n<k>On 0|1`, `n<k>Type 0..2`. Sent on clicks only, never on an echo.
 Every press arrives in onclick (there is no ondblclick handler), so fast repeated clicks all count.
*/

"use strict";

autowatch = 1;                  // re-load this file automatically when it is saved
inlets = 1;
outlets = 2;

mgraphics.init();
mgraphics.relative_coords = 0;   // pixel coordinates, (0,0) top-left
mgraphics.autofill = 0;

var tag = "smotheSpace";         // prefix of every Console line
var viewBox = (this && this.box) ? this.box : null;   // for the Info View text

// loadModule(sub, name): require() from the subfolder sub, then the bare name; one Console line if both fail
function loadModule(sub, name) {
    var firstErr = null, paths = ["./" + sub + "/" + name, name];
    for (var i = 0; i < paths.length; i++) {
        try {
            var m = require(paths[i]);
            if (m) return m;
        } catch (e) {
            if (firstErr === null) firstErr = e;
        }
    }
    post(tag + ": could not load module " + name + " (" + firstErr + ")\n");
    return null;
}

var mStrip = loadModule("js/view", "strip_view.js");
var modulesOk = !!mStrip;

// ---------------------------------------------------------------- state
// Parameter values in gen~ units; the defaults are the gen~ Param defaults until the echoes arrive.
var params = {};
(function () {
    var on = [1, 0, 0, 0, 0, 1], type = [0, 1, 1, 1, 1, 2], freq = [60, 200, 800, 3000, 8000, 16000], amt = [-1, 0, 0, 0, 0, -1];
    for (var k = 1; k <= 6; k++) {
        params["n" + k + "On"] = on[k - 1];
        params["n" + k + "Type"] = type[k - 1];
        params["n" + k + "Freq"] = freq[k - 1];
        params["n" + k + "Amt"] = amt[k - 1];
        params["n" + k + "Width"] = 1;
    }
})();
var sel = 1;                    // selected node 1..6
var hover = null;               // hit() result under the pointer, or null
var infoText = "";              // Info View text last sent

// Theme tokens asked from live.colors, their role and fallback
var TOKENS = ["live_value_arc", "live_control_selection", "live_control_fg", "live_control_fg_zombie",
    "live_surface_bg", "live_control_bg", "live_contrast_frame"];
var ROLES = ["curve", "accent", "fg", "dim", "bg", "cell", "frame"];
var colors = {
    curve: [0.31, 0.765, 0.851, 1], accent: [1, 0.655, 0.2, 1], fg: [0.878, 0.878, 0.878, 1], dim: [0.541, 0.541, 0.541, 1],
    bg: [0.173, 0.173, 0.173, 1], cell: [0.141, 0.141, 0.141, 1], frame: [0.102, 0.102, 0.102, 1]
};

// theme(): ask live.colors for the theme tokens (the replies arrive in anything())
function theme() {
    for (var i = 0; i < TOKENS.length; i++) outlet(0, TOKENS[i]);
}

// anything(): colour reply or parameter echo; repaint only if the change is visible
function anything() {
    var t = TOKENS.indexOf(messagename);
    if (arguments.length >= 4 && t >= 0) {
        colors[ROLES[t]] = [Number(arguments[0]), Number(arguments[1]), Number(arguments[2]), Number(arguments[3])];
        mgraphics.redraw();
    } else if (arguments.length === 1 && params.hasOwnProperty(messagename)) {
        var v = Number(arguments[0]);
        if (v === params[messagename]) return;
        params[messagename] = v;
        // cells show every On / Type; Freq / Amt / Q appear only for the selected node
        if (/(On|Type)$/.test(messagename) || Number(messagename.charAt(1)) === sel) mgraphics.redraw();
    }
}

// selNode(n): select a node 1..6 (no message out)
function selNode(n) {
    n = Math.max(1, Math.min(6, Math.round(Number(n))));
    if (n !== sel) { sel = n; mgraphics.redraw(); }
}

// hitAt(x, y): the element at a pointer position, or null
function hitAt(x, y) {
    return modulesOk ? mStrip.hit(mgraphics.size[0], mgraphics.size[1], x, y) : null;
}

// setParam(name, v): take the new value at once and send it to the patch
function setParam(name, v) {
    params[name] = v;
    outlet(1, name, v);
    mgraphics.redraw();
}

// onclick(x, y, button): a press selects the cell's node; on the On square it also toggles On, on the type
// button it cycles Low Shelf -> Bell -> High Shelf
function onclick(x, y, but) {
    var h = but ? hitAt(x, y) : null;
    if (!h || h.node === 0) return;
    outlet(1, "selNode", h.node);
    selNode(h.node);
    var n = "n" + h.node;
    if (h.part === "on") setParam(n + "On", params[n + "On"] > 0.5 ? 0 : 1);
    else if (h.part === "type") setParam(n + "Type", (params[n + "Type"] + 1) % 3);
}
onclick.local = 1;

// helpFor(h): Info View text of the element
function helpFor(h) {
    if (!h) return "";
    if (h.part === "on") return "Node " + h.node + " On: switch the node on or off.";
    if (h.part === "type") return "Node " + h.node + " Type: click to cycle Low Shelf, Bell, High Shelf.";
    if (h.part === "number") return "Node " + h.node + ": select it for the knobs and the display.";
    return "Selected node: type, frequency, amount and Q.";
}

// setHover(h): highlight and Info View text, each only when it changes
function setHover(h) {
    var changed = (h ? h.part + h.node : "") !== (hover ? hover.part + hover.node : "");
    hover = h;
    if (!changed) return;
    var text = helpFor(h);
    if (text !== infoText) {
        infoText = text;
        if (viewBox) viewBox.message("annotation", text);
    }
    mgraphics.redraw();
}

// onidle(x, y): mouse moves over the strip without a button
function onidle(x, y) { setHover(hitAt(x, y)); }

// onidleout(): mouse left the strip
function onidleout() { setHover(null); }

// onresize(w, h): repaint when the device is resized
function onresize(w, h) { mgraphics.redraw(); }
onresize.local = 1;

// paint(): the strip; if the module failed to load, a hint only
function paint() {
    var g = mgraphics;
    if (!modulesOk) {
        g.select_font_face("Ableton Sans Medium Regular");
        g.set_font_size(8);
        g.set_source_rgba(1, 0.4, 0.4, 1);
        g.move_to(2, 12);
        g.show_text(tag + ": module load failed - see Max Console");
        return;
    }
    mStrip.draw(g, g.size[0], g.size[1], { params: params, sel: sel, colors: colors, hover: hover });
}
