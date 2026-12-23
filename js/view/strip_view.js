/*
 strip_view.js  --  layout, hit test, value texts and drawing of the node strip (design size 360 x 32)

 WHAT   Six cells (node number, On square, type button with a filter shape icon and a down triangle) in the top
        18 px, gap 3; below them one readout line with the selected node's values and a short mouse hint.
        layout(W, H) gives the rectangles, hit(W, H, x, y) the element under the pointer, readout() / fmtFreq() /
        fmtAmt() / qFromOct() the texts, draw() paints everything.
 WHY    Drawing and clicking must agree on every rectangle, so both use layout(). No Max globals: the caller passes
        the drawing context and the state.
 API    draw(g, W, H, {params, sel, colors, hover}); colors = {curve, accent, fg, dim, bg, cell, frame} as [r,g,b,a];
        hover = a hit() result or null.
*/

"use strict";

var GAP = 3, STRIP_H = 18;
var TYPE_NAMES = ["Low Shelf", "Bell", "High Shelf"];
var HINT = "dbl-click: add node \u00b7 Alt-click: off";
var FONT = "Ableton Sans Medium Regular", BOLD = "Ableton Sans Bold Regular";
// icon paths in a 14 x 12 box, one per type: "M x y", "H x", "C x1 y1 x2 y2 x y"
var ICONS = [
    [["M", 1, 3], ["H", 5], ["C", 7.5, 3, 6.5, 9, 9, 9], ["H", 13]],
    [["M", 1, 9], ["H", 4], ["C", 6, 9, 5.5, 3, 7, 3], ["C", 8.5, 3, 8, 9, 10, 9], ["H", 13]],
    [["M", 1, 9], ["H", 5], ["C", 7.5, 9, 6.5, 3, 9, 3], ["H", 13]]
];

// layout(W, H): {cells: [{x, y, w, h, num, on, type}], readout} rectangles in whole pixels
function layout(W, H) {
    var cells = [], pitch = (W + GAP) / 6;
    for (var i = 0; i < 6; i++) {
        var x = Math.round(i * pitch), w = Math.round((i + 1) * pitch) - GAP - x;
        var num = { x: x + 2, y: 2, w: 9, h: 14 };
        var type = { x: x + w - 26, y: 3, w: 24, h: 13 };
        var on = { x: Math.round((num.x + num.w + type.x - 11) / 2), y: 4, w: 11, h: 11 };
        cells.push({ x: x, y: 0, w: w, h: STRIP_H, num: num, on: on, type: type });
    }
    return { cells: cells, readout: { x: 0, y: H - 11, w: W, h: 11 } };
}

// inside(r, x, y): is the point in the rectangle (right / bottom edge excluded)
function inside(r, x, y) { return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h; }

// hit(W, H, x, y): {part: "on" | "type" | "number", node: 1..6}, {part: "readout", node: 0} or null.
// "number" covers the digit and all free area of a cell.
function hit(W, H, x, y) {
    var l = layout(W, H);
    for (var i = 0; i < 6; i++) {
        var c = l.cells[i];
        if (!inside(c, x, y)) continue;
        return { part: inside(c.on, x, y) ? "on" : inside(c.type, x, y) ? "type" : "number", node: i + 1 };
    }
    return inside(l.readout, x, y) ? { part: "readout", node: 0 } : null;
}

// fmtFreq(f): "800 Hz", "1.18 kHz", "12.3 kHz"
function fmtFreq(f) {
    if (f < 999.5) return Math.round(f) + " Hz";
    return (f / 1000).toFixed(f < 9995 ? 2 : 1) + " kHz";
}

// fmtAmt(a): amount -1..1 as signed percent: "+60 %", "0 %", "-80 %"
function fmtAmt(a) {
    var p = Math.round(a * 100);
    return (p > 0 ? "+" : "") + p + " %";
}

// qFromOct(oct): filter quality Q of a bandwidth given in octaves (the parameters are in octaves, the user reads Q)
function qFromOct(oct) { return 1 / (Math.pow(2, oct / 2) - Math.pow(2, -oct / 2)); }

// readout(k, params): the line describing node k
function readout(k, p) {
    var n = "n" + k;
    return ["Node " + k, TYPE_NAMES[p[n + "Type"]], fmtFreq(p[n + "Freq"]), fmtAmt(p[n + "Amt"]),
        "Q " + qFromOct(p[n + "Width"]).toFixed(2)].concat(p[n + "On"] > 0.5 ? [] : ["off"]).join(" \u00b7 ");
}

// paintColor(g, c, alpha): set colour c, its alpha multiplied by alpha
function paintColor(g, c, alpha) { g.set_source_rgba(c[0], c[1], c[2], c[3] * (alpha === undefined ? 1 : alpha)); }

// fillRect(g, r, c, alpha): filled rectangle
function fillRect(g, r, c, alpha) {
    paintColor(g, c, alpha);
    g.rectangle(r.x, r.y, r.w, r.h);
    g.fill();
}

// frameRect(g, r, c, alpha): 1 px border just inside the rectangle
function frameRect(g, r, c, alpha) {
    paintColor(g, c, alpha);
    g.set_line_width(1);
    g.rectangle(r.x + 0.5, r.y + 0.5, r.w - 1, r.h - 1);
    g.stroke();
}

// drawIcon(g, type, x, y): stroke the filter shape of a type with its 14 x 12 box at (x, y), colour already set
function drawIcon(g, type, x, y) {
    var path = ICONS[type], cy = 0;
    g.set_line_width(1.4);
    for (var i = 0; i < path.length; i++) {
        var s = path[i];
        if (s[0] === "M") { g.move_to(x + s[1], y + s[2]); cy = s[2]; }
        else if (s[0] === "H") g.line_to(x + s[1], y + cy);
        else { g.curve_to(x + s[1], y + s[2], x + s[3], y + s[4], x + s[5], y + s[6]); cy = s[6]; }
    }
    g.stroke();
}

// drawCell(g, c, k, st): one node cell; an Off node's cell is dimmer
function drawCell(g, c, k, st) {
    var col = st.colors, on = st.params["n" + k + "On"] > 0.5, selected = st.sel === k;
    var hot = st.hover && st.hover.node === k ? st.hover.part : null;
    fillRect(g, c, col.cell, on ? 1 : 0.5);
    if (selected) fillRect(g, c, col.accent, 0.18);
    frameRect(g, c, selected ? col.accent : hot === "number" ? col.fg : col.frame);

    g.select_font_face(BOLD);
    g.set_font_size(8);
    paintColor(g, on ? col.fg : col.dim);
    g.move_to(c.num.x + 2, 12);
    g.show_text(String(k));

    if (on) fillRect(g, c.on, col.curve);
    else { fillRect(g, c.on, col.bg); frameRect(g, c.on, col.dim); }

    var b = c.type;
    fillRect(g, b, col.bg);
    frameRect(g, b, col.frame);
    paintColor(g, on ? col.curve : col.dim);
    drawIcon(g, st.params["n" + k + "Type"], b.x + 2, b.y + 1);
    paintColor(g, col.dim);
    g.move_to(b.x + b.w - 7, b.y + 5);
    g.line_to(b.x + b.w - 2, b.y + 5);
    g.line_to(b.x + b.w - 4.5, b.y + 9);
    g.close_path();
    g.fill();

    if (hot === "on" || hot === "type") {
        var r = hot === "on" ? c.on : c.type;
        frameRect(g, { x: r.x - 1, y: r.y - 1, w: r.w + 2, h: r.h + 2 }, col.fg, 0.7);
    }
}

// drawReadout(g, W, H, st): values on the left; the hint on the right only if it does not collide
function drawReadout(g, W, H, st) {
    var text = readout(st.sel, st.params), base = H - 3;
    g.select_font_face(FONT);
    g.set_font_size(8);
    var leftW = g.text_measure(text)[0];
    paintColor(g, st.colors.fg);
    g.move_to(0, base);
    g.show_text(text);
    g.set_font_size(7);
    var hintW = g.text_measure(HINT)[0];
    if (leftW + 8 + hintW > W) return;
    paintColor(g, st.colors.dim);
    g.move_to(W - hintW, base);
    g.show_text(HINT);
}

// draw(g, W, H, st): device background, six cells, readout line
function draw(g, W, H, st) {
    fillRect(g, { x: 0, y: 0, w: W, h: H }, st.colors.bg);
    var cells = layout(W, H).cells;
    for (var i = 0; i < 6; i++) drawCell(g, cells[i], i + 1, st);
    drawReadout(g, W, H, st);
}

if (typeof module !== "undefined") {
    module.exports = { layout: layout, hit: hit, fmtFreq: fmtFreq, fmtAmt: fmtAmt, qFromOct: qFromOct, readout: readout, draw: draw, TYPE_NAMES: TYPE_NAMES };
}
