/*
 curve_view.js  --  range dimming, node weight curve, range lines and handles

 WHAT   create(layout, nodes, prims, canvas) -> { drawDim(g, W, H, p), draw(g, W, H, p, sel, colors, hl) }. drawDim darkens the
        area outside the band between Range Low and Range High, whichever is lower (below the curve). draw: guide line of the selected node, weight fill and
        curve (141 points, rebuilt only when a node parameter or the width changes), the two range lines with their
        value labels (kept clear of the info icon at the top right; hl = "lo" / "hi": that line white 1.5 px) and the numbered handles of the On nodes, the selected one last.
 WHY    Weight curve and handles stay bright on top of the dimmed spectrum; handles lie above the range lines.
        Curve and handles use the theme colours passed in;
        canvas = grey level 0..1 of the canvas (label boxes, handle fill).
*/

"use strict";

var N = 140;                                   // curve segments
var ICON_SPACE = 16;       // range labels end this far left of the right edge: the info icon sits in the top right corner

// create(layout, nodes, prims, canvas): curve drawing with a cached weight curve
function create(layout, nodes, prims, canvas) {
    var cx = new Float64Array(N + 1), cw = new Float64Array(N + 1), cacheKey = "";

    // setColor(g, c, a): source colour c with alpha a
    function setColor(g, c, a) { g.set_source_rgba(c[0], c[1], c[2], a); }

    // prepare(W, list): weight at every curve point, only after a change
    function prepare(W, list) {
        var key = W + "|" + list.map(function (n) { return [n.on, n.type, n.freq, n.amt, n.width].join(","); }).join(";");
        if (key === cacheKey) return;
        cacheKey = key;
        for (var s = 0; s <= N; s++) {
            var f = layout.F_MIN * Math.pow(layout.F_MAX / layout.F_MIN, s / N);
            cx[s] = layout.xOfHz(f, W);
            cw[s] = nodes.weight(list, f);
        }
    }

    // curvePath(g, W, H): the curve from the left edge to the right edge (starts with move_to)
    function curvePath(g, W, H) {
        g.move_to(0, layout.yOfWeight(cw[0], H));
        for (var s = 0; s <= N; s++) g.line_to(cx[s], layout.yOfWeight(cw[s], H));
        g.line_to(W, layout.yOfWeight(cw[N], H));
    }

    // drawDim(g, W, H, p): dim what lies outside the processed range
    function drawDim(g, W, H, p) {
        var lo = Math.min(p.rangeLoHz, p.rangeHiHz), hi = Math.max(p.rangeLoHz, p.rangeHiHz);
        g.set_source_rgba(0.031, 0.031, 0.031, 0.45);
        if (lo > layout.F_MIN + 0.001) { g.rectangle(0, 0, layout.rangeX(lo, W), H); g.fill(); }
        if (hi < layout.F_MAX - 0.001) {
            var x = layout.rangeX(hi, W);
            g.rectangle(x, 0, W - x, H);
            g.fill();
        }
    }

    // rangeLine(g, W, H, hz, isLow, colors, lit): line plus value label inside the range, lit = hovered / dragged
    function rangeLine(g, W, H, hz, isLow, colors, lit) {
        var x = Math.round(layout.rangeX(hz, W)) + 0.5, txt = layout.fmtShort(hz);
        if (lit) g.set_source_rgba(1, 1, 1, 1);
        else setColor(g, colors.fg, 0.8);
        g.set_line_width(lit ? 1.5 : 1);
        g.move_to(x, 0);
        g.line_to(x, H);
        g.stroke();
        g.set_line_width(1);
        g.select_font_face("Ableton Sans Medium Regular");
        g.set_font_size(7);
        var tw = g.text_measure(txt)[0] + 6, lx = Math.min(isLow ? x + 2 : x - 2 - tw, W - ICON_SPACE - tw);
        g.set_source_rgba(canvas, canvas, canvas, 0.92);
        g.rectangle(lx, 1, tw, 9);
        g.fill();
        setColor(g, colors.fg, 0.9);
        g.move_to(lx + 3, 8);
        g.show_text(txt);
    }

    // handle(g, W, H, node, num, selected, colors): numbered circle
    function handle(g, W, H, node, num, selected, colors) {
        var pos = layout.handlePos(node, W, H), a = colors.accent, s = String(num);
        g.arc(pos.x, pos.y, 6, 0, 2 * Math.PI);
        if (selected) setColor(g, a, 1); else g.set_source_rgba(canvas, canvas, canvas, 0.9);
        g.fill();
        g.arc(pos.x, pos.y, 6, 0, 2 * Math.PI);
        setColor(g, a, 1);
        g.set_line_width(1.4);
        g.stroke();
        g.set_line_width(1);
        g.select_font_face("Ableton Sans Bold Regular");
        g.set_font_size(7.5);
        if (selected) g.set_source_rgba(canvas, canvas, canvas, 1);
        else g.set_source_rgba(a[0] + (1 - a[0]) * 0.45, a[1] + (1 - a[1]) * 0.45, a[2] + (1 - a[2]) * 0.45, 1);
        g.move_to(pos.x - g.text_measure(s)[0] / 2, pos.y + 2.7);
        g.show_text(s);
    }

    // draw(g, W, H, p, sel, colors, hl): guide, weight fill and curve, range lines, handles (sel = 1..6)
    function draw(g, W, H, p, sel, colors, hl) {
        var list = nodes.nodesFrom(p), c = colors.curve, yc = H / 2, i, s;
        prepare(W, list);
        var selected = list[sel - 1];
        if (selected && selected.on > 0.5) prims.vline(g, layout.xOfHz(selected.freq, W) - 0.5, H, c[0], c[1], c[2], 0.14);
        g.move_to(0, yc);
        g.line_to(0, layout.yOfWeight(cw[0], H));
        for (s = 0; s <= N; s++) g.line_to(cx[s], layout.yOfWeight(cw[s], H));
        g.line_to(W, layout.yOfWeight(cw[N], H));
        g.line_to(W, yc);
        g.close_path();
        setColor(g, c, 0.13);
        g.fill();
        curvePath(g, W, H);
        g.set_source_rgba(0, 0, 0, 0.45);
        g.set_line_width(3);
        g.stroke();
        curvePath(g, W, H);
        setColor(g, c, 1);
        g.set_line_width(1.5);
        g.stroke();
        g.set_line_width(1);
        rangeLine(g, W, H, p.rangeLoHz, true, colors, hl === "lo");
        rangeLine(g, W, H, p.rangeHiHz, false, colors, hl === "hi");
        for (i = 0; i < list.length; i++) if (i !== sel - 1 && list[i].on > 0.5) handle(g, W, H, list[i], i + 1, false, colors);
        if (selected && selected.on > 0.5) handle(g, W, H, selected, sel, true, colors);
    }

    return { drawDim: drawDim, draw: draw };
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
