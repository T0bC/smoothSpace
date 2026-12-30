/*
 strip_view.js  --  layout, hit test and drawing of the node strip (design size 360 x 12)

 WHAT   The bottom row of the six node cells (gap 2): the On square and the node number as a centred pair, the
        selection and the dimming. The row above (filter shape dropdown) is one live.menu per node in the patch, at
        the same x positions and widths. Each cell is painted 1 px inside its width, in line with the box the menu
        draws; the selected cell is a lighter grey, without frame or outline (as in EQ Eight). layout(W, H) gives the
        rectangles, hit(x, y, W, H) the element under the pointer, draw() paints everything. The strip starts 1 px
        above the number row's own 11 px (it covers the empty last row of the menu), so square and number are
        placed from the bottom.
 WHY    Drawing and clicking must agree on every rectangle, so both use layout(). A v8ui covers any box it
        overlaps, so it ends below the menus. No Max globals: the caller passes the drawing context and the state.
 API    draw(g, W, H, {params, sel, colors, hover}); colors = {accent, fg, dim, bg} as [r,g,b,a] (bg = device surface);
        hover = a hit() result or null.
*/

"use strict";

var NODE_COUNT = 6;                             // EQ nodes (cells), numbered from 1
var GAP = 2;
var ON_SIZE = 9;                                // On square, centred below the top row
var SELECT_MIX = 0.14;                          // selected cell: the surface colour mixed this far towards white
var ON_PAD_X = 3;                               // the On click area is this much wider on each side, full height
var NUM_GAP = 4, NUM_W = 5, NUM_BASELINE = 2;   // node number right of the square, its baseline above the bottom
var BOLD = "Ableton Sans Bold Regular";

// layout(W, H): {cells: [{x, y, w, h, on, onHit, num}]} in whole pixels; num is the number's text origin
function layout(W, H) {
    var cells = [], pitch = (W + GAP) / NODE_COUNT;
    for (var i = 0; i < NODE_COUNT; i++) {
        var x = Math.round(i * pitch), w = Math.round((i + 1) * pitch) - GAP - x;
        var on = { x: x + Math.round((w - ON_SIZE - NUM_GAP - NUM_W) / 2), y: 1 + Math.round((H - 1 - ON_SIZE) / 2), w: ON_SIZE, h: ON_SIZE };
        var onHit = { x: on.x - ON_PAD_X, y: 0, w: on.w + 2 * ON_PAD_X, h: H };
        var num = { x: on.x + on.w + NUM_GAP, y: H - NUM_BASELINE };
        cells.push({ x: x, y: 0, w: w, h: H, on: on, onHit: onHit, num: num });
    }
    return { cells: cells };
}

// inside(r, x, y): is the point in the rectangle (right / bottom edge excluded)
function inside(r, x, y) { return x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h; }

// hit(x, y, W, H): {part: "on" | "number", node: 1..6} or null. "number" is every other point of a cell.
function hit(x, y, W, H) {
    var cells = layout(W, H).cells;
    for (var i = 0; i < NODE_COUNT; i++) {
        var c = cells[i];
        if (!inside(c, x, y)) continue;
        return { part: inside(c.onHit, x, y) ? "on" : "number", node: i + 1 };
    }
    return null;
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

// lighter(c): colour c mixed towards white, the selected cell's grey
function lighter(c) {
    return [c[0] + SELECT_MIX * (1 - c[0]), c[1] + SELECT_MIX * (1 - c[1]), c[2] + SELECT_MIX * (1 - c[2]), c[3]];
}

// drawCell(g, c, k, st): the lower half of one node cell; an Off node's number is dimmed
function drawCell(g, c, k, st) {
    var col = st.colors, on = st.params["n" + k + "On"] > 0.5, selected = st.sel === k;
    var hot = st.hover && st.hover.node === k ? st.hover.part : null;
    var box = { x: c.x + 1, y: c.y, w: c.w - 2, h: c.h };
    fillRect(g, box, selected ? lighter(col.bg) : col.bg);
    if (hot === "number") frameRect(g, box, col.fg, 0.3);

    if (on) fillRect(g, c.on, col.accent);
    else { fillRect(g, c.on, col.bg); frameRect(g, c.on, col.dim); }

    g.select_font_face(BOLD);
    g.set_font_size(9);
    paintColor(g, on ? col.fg : col.dim);
    g.move_to(c.num.x, c.num.y);
    g.show_text(String(k));

    if (hot === "on") frameRect(g, { x: c.on.x - 1, y: c.on.y - 1, w: c.on.w + 2, h: c.on.h + 2 }, col.fg, 0.7);
}

// draw(g, W, H, st): device background and six cells
function draw(g, W, H, st) {
    fillRect(g, { x: 0, y: 0, w: W, h: H }, st.colors.bg);
    var cells = layout(W, H).cells;
    for (var i = 0; i < NODE_COUNT; i++) drawCell(g, cells[i], i + 1, st);
}

if (typeof module !== "undefined") {
    module.exports = { layout: layout, hit: hit, draw: draw };
}
