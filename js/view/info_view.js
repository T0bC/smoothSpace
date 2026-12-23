/*
 info_view.js  --  the "i" icon in the bottom right corner of the display, with the red update dot

 WHAT   create() -> { hit(x, y, W, H), draw(g, W, H, hot, dot, colors) }. A canvas-coloured disc (2 px wider, so lines
        under the icon stop short of it), then a disc with the i cut out (opposite winding), dimmed until the pointer is over it; the dot appears only while a newer release exists.
 WHY    The display covers its whole box, so an overlay has to be drawn inside it.
*/

"use strict";

var R = 5, EDGE = 8;                          // radius and distance of the centre from the right / bottom edge

// create(): icon hit test and drawing
function create() {
    // hit(x, y, W, H): true over the icon (2 px margin)
    function hit(x, y, W, H) {
        var dx = x - (W - EDGE), dy = y - (H - EDGE);
        return dx * dx + dy * dy <= (R + 2) * (R + 2);
    }

    // draw(g, W, H, hot, dot, colors): icon, brighter when hot, red dot when dot is set
    function draw(g, W, H, hot, dot, colors) {
        var cx = W - EDGE, cy = H - EDGE, ir = 0.8, dotY = cy - 2, y1 = cy - 0.3, y2 = cy + 3;
        g.set_source_rgba(0.118, 0.118, 0.118, 1);        // backing: lines under the icon end before it
        g.arc(cx, cy, R + 2, 0, 2 * Math.PI);
        g.fill();
        g.set_source_rgba(colors.fg[0], colors.fg[1], colors.fg[2], hot ? 0.95 : 0.45);
        g.arc(cx, cy, R, 0, 2 * Math.PI);
        g.close_path();
        g.move_to(cx + ir, dotY);
        g.arc_negative(cx, dotY, ir, 0, -2 * Math.PI);
        g.close_path();
        g.move_to(cx + ir, y1);
        g.arc_negative(cx, y1, ir, 0, Math.PI);
        g.line_to(cx - ir, y2);
        g.arc_negative(cx, y2, ir, Math.PI, 0);
        g.close_path();
        g.fill();
        if (dot) {
            g.set_source_rgba(colors.record[0], colors.record[1], colors.record[2], 1);
            g.arc(W - 4, H - 12, 2, 0, 2 * Math.PI);
            g.fill();
        }
    }

    return { hit: hit, draw: draw };
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
