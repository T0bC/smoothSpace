/*
 prims.js  --  small drawing helpers shared by the view modules

 WHAT   hline / vline (1 px lines on a drawing context).
 WHY    Several view modules need them without requiring each other
        (main_view.js passes this module to them, factory pattern create(layout, prims)).
 API    module.exports = { hline, vline }; g = a drawing context (mgraphics or an offscreen MGraphics).
*/

"use strict";

// hline(g, y, w, r, gr, b, a): 1 px horizontal line across the view, snapped to pixels.
function hline(g, y, w, r, gr, b, a) {
    var yy = Math.round(y) + 0.5;
    g.set_source_rgba(r, gr, b, a);
    g.set_line_width(1);
    g.move_to(0, yy);
    g.line_to(w, yy);
    g.stroke();
}

// vline(g, x, h, r, gr, b, a): 1 px vertical line over the full height.
function vline(g, x, h, r, gr, b, a) {
    var xx = Math.round(x) + 0.5;
    g.set_source_rgba(r, gr, b, a);
    g.set_line_width(1);
    g.move_to(xx, 0);
    g.line_to(xx, h);
    g.stroke();
}

if (typeof module !== "undefined") {
    module.exports = { hline: hline, vline: vline };
}
