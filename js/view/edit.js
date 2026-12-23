/*
 edit.js  --  pure mouse / keyboard editing logic of the display (no Max globals)

 WHAT   create(layout) -> { hit, press, drag, release, dblclick, key, dragging, target } and the functions keyName and
        describe. hit() says what lies under the pointer: a node handle (radius 9, On nodes only, selected first, then
        nearest), the info icon, a range line (within 4 px), the gain chip or the empty display, in that order. press /
        drag / dblclick / key return the changes as a list of [name, value] in gen~ units (n<k>Freq, n<k>Amt, n<k>Width,
        n<k>On, rangeLoHz, rangeHiHz, selNode); they never change the parameter object p passed in.
 WHY    The editing rules are testable without Max; the entry file only forwards events and sends the list on.
 opt    { icon: function(x, y), chip: function(x, y) } tell hit() where the overlays are (both optional).
*/

"use strict";

var HANDLE_R = 9, LINE_PX = 4;
var GAP = Math.pow(2, 1 / 6);                 // smallest band between Range Low and Range High
var TYPE_NAMES = ["low shelf", "bell", "high shelf"];
// Max key codes (ASCII values of the key object): arrows 28..31, Backspace 8, Delete 127
var KEYS = { 28: "left", 29: "right", 30: "up", 31: "down", 8: "delete", 127: "delete" };

// keyName(code, textChar): "left" / "right" / "up" / "down" / "delete", or null for any other key
function keyName(code, textChar) { return KEYS[textChar] || KEYS[code] || null; }

// describe(hit, p): Info View text for the element under the pointer
function describe(hit, p) {
    if (hit.kind === "handle") {
        var type = TYPE_NAMES[Math.round(p["n" + hit.node + "Type"])] || "bell";
        return "Node " + hit.node + " (" + type + "). Drag: frequency and amount. Alt-click or double-click: off. Arrow keys: fine steps, Delete: off.";
    }
    if (hit.kind === "range") {
        return (hit.which === "lo" ? "Range Low: nothing below this frequency is processed." : "Range High: nothing above this frequency is processed.") +
            " Drag to move, double-click to reset.";
    }
    if (hit.kind === "chip") return "Display gain: lifts quiet input into view. It changes the picture only, not the audio.";
    if (hit.kind === "icon") return "Open the project page in the browser. A red dot means a newer release exists.";
    return "Spectrum display. Double-click an empty place to add a node.";
}

// clamp(v, lo, hi): v limited to lo..hi
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

// percent(a): amount in 1 % steps within -1..1
function percent(a) { return Math.round(clamp(a, -1, 1) * 100) / 100; }

// create(layout): editing logic with its own drag state
function create(layout) {
    var state = null;          // active drag, null = none

    // clampHz(f): f limited to the display range
    function clampHz(f) { return clamp(f, layout.F_MIN, layout.F_MAX); }

    // pos(p, k, W, H): centre of the handle of node k
    function pos(p, k, W, H) { return layout.handlePos({ freq: p["n" + k + "Freq"], amt: p["n" + k + "Amt"] }, W, H); }

    // dist(x, y, q): distance of the pointer from point q
    function dist(x, y, q) { return Math.sqrt((x - q.x) * (x - q.x) + (y - q.y) * (y - q.y)); }

    // hit(x, y, W, H, p, sel, opt): the element under the pointer
    function hit(x, y, W, H, p, sel, opt) {
        opt = opt || {};
        var best = 0, bestD = Infinity, k, d;
        for (k = 1; k <= 6; k++) {
            if (!(p["n" + k + "On"] > 0.5)) continue;
            d = dist(x, y, pos(p, k, W, H));
            if (d > HANDLE_R) continue;
            if (k === sel) return { kind: "handle", node: k };
            if (d < bestD) { bestD = d; best = k; }
        }
        if (best) return { kind: "handle", node: best };
        if (opt.icon && opt.icon(x, y)) return { kind: "icon" };
        var dl = Math.abs(x - layout.rangeX(p.rangeLoHz, W)), dh = Math.abs(x - layout.rangeX(p.rangeHiHz, W));
        if (Math.min(dl, dh) <= LINE_PX) return { kind: "range", which: dl <= dh ? "lo" : "hi" };
        if (opt.chip && opt.chip(x, y)) return { kind: "chip" };
        return { kind: "empty" };
    }

    // press(x, y, W, H, p, sel, opt, alt): mouse down; starts a drag on a handle or range line
    function press(x, y, W, H, p, sel, opt, alt) {
        var h = hit(x, y, W, H, p, sel, opt), out = [];
        state = null;
        if (h.kind === "handle") {
            var k = h.node;
            if (alt) return [["n" + k + "On", 0]];
            var c = pos(p, k, W, H);
            state = { kind: "handle", node: k, x: x, y: y, dx: c.x - x, dy: c.y - y,
                      freq: p["n" + k + "Freq"], amt: p["n" + k + "Amt"] };
            state.sentFreq = state.freq;
            state.sentAmt = state.amt;
            if (k !== sel) out.push(["selNode", k]);
        } else if (h.kind === "range") {
            var name = h.which === "lo" ? "rangeLoHz" : "rangeHiHz";
            state = { kind: "range", which: h.which, x: x, dx: layout.rangeX(p[name], W) - x, start: p[name], sent: p[name] };
        }
        return out;
    }

    // drag(x, y, W, H, p): mouse moved with the button held; only values that differ from the last sent ones
    function drag(x, y, W, H, p) {
        var out = [];
        if (!state) return out;
        if (state.kind === "handle") {
            // an axis the pointer has not left keeps its start value, so the handle cannot jump on press
            var f = x === state.x ? state.freq : Math.round(clampHz(layout.hzOfX(x + state.dx, W)) * 100) / 100;
            var a = y === state.y ? state.amt : percent(layout.amountOfY(y + state.dy, H));
            if (Math.abs(f - state.sentFreq) > 0.005) { state.sentFreq = f; out.push(["n" + state.node + "Freq", f]); }
            if (Math.abs(a - state.sentAmt) > 0.0005) { state.sentAmt = a; out.push(["n" + state.node + "Amt", a]); }
        } else {
            var lo = state.which === "lo";
            var v = x === state.x ? state.start : clampHz(layout.hzOfX(x + state.dx, W));
            if (x !== state.x) v = lo ? Math.max(layout.F_MIN, Math.min(v, p.rangeHiHz / GAP)) : Math.min(layout.F_MAX, Math.max(v, p.rangeLoHz * GAP));
            if (Math.abs(v - state.sent) > 0.005) { state.sent = v; out.push([lo ? "rangeLoHz" : "rangeHiHz", v]); }
        }
        return out;
    }

    // release(): end of the drag
    function release() { state = null; }

    // dblclick(x, y, W, H, p, sel, opt, alt): handle off, range line reset or next free node on
    function dblclick(x, y, W, H, p, sel, opt, alt) {
        state = null;
        if (alt) return [];                    // Alt-click already acted on each press
        var h = hit(x, y, W, H, p, sel, opt);
        if (h.kind === "handle") return [["n" + h.node + "On", 0]];
        if (h.kind === "range") {
            var name = h.which === "lo" ? "rangeLoHz" : "rangeHiHz", def = h.which === "lo" ? layout.F_MIN : layout.F_MAX;
            return Math.abs(p[name] - def) > 0.005 ? [[name, def]] : [];
        }
        if (h.kind !== "empty") return [];
        for (var k = 1; k <= 6; k++) {
            if (p["n" + k + "On"] > 0.5) continue;
            var pre = "n" + k;
            return [[pre + "Freq", Math.round(clampHz(layout.hzOfX(x, W)) * 100) / 100],
                    [pre + "Amt", percent(layout.amountOfY(y, H))],
                    [pre + "Width", Math.round(p[pre + "Type"]) === 1 ? 1 : 1.2],
                    [pre + "On", 1], ["selNode", k]];
        }
        return [];
    }

    // key(name, shift, p, sel): keyboard step of the selected node
    function key(name, shift, p, sel) {
        var pre = "n" + sel;
        if (!(p[pre + "On"] > 0.5)) return [];
        if (name === "delete") return [[pre + "On", 0]];
        if (name === "left" || name === "right") {
            var oct = (shift ? 1 / 3 : 1 / 12) * (name === "left" ? -1 : 1);
            var f = clampHz(p[pre + "Freq"] * Math.pow(2, oct));
            return Math.abs(f - p[pre + "Freq"]) > 0.005 ? [[pre + "Freq", f]] : [];
        }
        if (name === "up" || name === "down") {
            var a = percent(p[pre + "Amt"] + (name === "up" ? 0.05 : -0.05));
            return Math.abs(a - p[pre + "Amt"]) > 0.0005 ? [[pre + "Amt", a]] : [];
        }
        return [];
    }

    // dragging(): true while a handle or range line is held
    function dragging() { return state !== null; }

    // target(): the held element in the shape of a hit() result, or null
    function target() {
        if (!state) return null;
        return state.kind === "handle" ? { kind: "handle", node: state.node } : { kind: "range", which: state.which };
    }

    return { hit: hit, press: press, drag: drag, release: release, dblclick: dblclick, key: key, dragging: dragging, target: target };
}

if (typeof module !== "undefined") {
    module.exports = { create: create, keyName: keyName, describe: describe };
}
