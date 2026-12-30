/*
 node_strip.js  --  smoothSpace v8ui entry file of the node strip: messages, state, clicks

 WHAT   The bottom row of the six node cells (On square, node number) below the filter shape menus.
        Clicks send parameter set messages; the drawing and hit test are in js/view/strip_view.js,
        the fallback theme colours in js/view/theme.js.
 WHY    The On switches are real Live parameters, so the strip only shows their echoes and asks the patch to set
        them.
 Messages (from the patch):
   <param> <value>   parameter echo in gen~ units (n1On .. n6On); other names are ignored
   selNode <1..6>    selected node
   theme             request the theme colours
   <token> r g b a   colour reply of live.colors
 Outlet 0: colour token names for live.colors.
 Outlet 1: `<name> <value>`: `selNode k`, `n<k>On 0|1`. Sent on clicks only, never on an echo.
 Every press arrives in onclick (there is no ondblclick handler), so fast repeated clicks all count.
*/

"use strict";

autowatch = 0;                  // no reload on file change: a reloaded script would hold default values
inlets = 1;
outlets = 2;

mgraphics.init();
mgraphics.relative_coords = 0;   // pixel coordinates, (0,0) top-left
mgraphics.autofill = 0;

var tag = "smoothSpace";         // prefix of every Console line
var viewBox = (this && this.box) ? this.box : null;   // for the Info View text

// loadModule(sub, name): require() from the subfolder sub, then the bare name; one Console line if both fail
// Duplicated in main_view.js on purpose: a shared loader module would need this same fallback to be loaded itself.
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
var mTheme = loadModule("js/view", "theme.js");
var modulesOk = !!(mStrip && mTheme);

// ---------------------------------------------------------------- state
var NODE_COUNT = 6;                      // EQ nodes, numbered from 1
// Parameter values in gen~ units; the defaults are the gen~ Param defaults until the echoes arrive.
var params = {};
(function () {
    var on = [1, 0, 0, 0, 0, 1];
    for (var k = 1; k <= NODE_COUNT; k++) params["n" + k + "On"] = on[k - 1];
})();
var selectedNode = 1;                    // selected node 1..NODE_COUNT
var hover = null;               // hit() result under the pointer, or null
var infoText = "";              // Info View text last sent

// Theme tokens asked from live.colors, their role and fallback
var TOKENS = ["live_control_selection", "live_control_fg", "live_control_fg_zombie", "live_surface_bg"];
var ROLES = ["accent", "fg", "dim", "bg"];
var shared = mTheme ? mTheme.FALLBACK : {};     // without the module only the load-failure hint is painted
var colors = { accent: shared.accent, fg: shared.fg, dim: shared.dim, bg: [0.173, 0.173, 0.173, 1] };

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
        mgraphics.redraw();
    }
}

// selNode(n): select a node 1..6 (no message out)
function selNode(n) {
    n = Math.max(1, Math.min(NODE_COUNT, Math.round(Number(n))));
    if (n !== selectedNode) { selectedNode = n; mgraphics.redraw(); }
}

// hitAt(x, y): the element at a pointer position, or null
function hitAt(x, y) {
    return modulesOk ? mStrip.hit(x, y, mgraphics.size[0], mgraphics.size[1]) : null;
}

// setParam(name, v): take the new value at once and send it to the patch
function setParam(name, v) {
    params[name] = v;
    outlet(1, name, v);
    mgraphics.redraw();
}

// onclick(x, y, button): a press selects the cell's node; on the On square it also toggles On
function onclick(x, y, but) {
    var h = but ? hitAt(x, y) : null;
    if (!h) return;
    outlet(1, "selNode", h.node);
    selNode(h.node);
    var n = "n" + h.node + "On";
    if (h.part === "on") setParam(n, params[n] > 0.5 ? 0 : 1);
}
onclick.local = 1;

// helpFor(h): Info View text of the element
function helpFor(h) {
    if (!h) return "";
    if (h.part === "on") return "Node " + h.node + " On: switch the node on or off.";
    return "Node " + h.node + ": select it for the knobs and the display. Double-click the display to add a node, " +
        "Alt-click a node there to switch it off.";
}

// setHover(h): highlight and Info View text, each only when it changes; over no element the text stays
function setHover(h) {
    var changed = (h ? h.part + h.node : "") !== (hover ? hover.part + hover.node : "");
    hover = h;
    if (!changed) return;
    var text = helpFor(h);
    if (text && text !== infoText) {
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
    mStrip.draw(g, g.size[0], g.size[1], { params: params, sel: selectedNode, colors: colors, hover: hover });
}
