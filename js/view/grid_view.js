/*
 grid_view.js  --  dark canvas, frequency / weight grid and the axis labels

 WHAT   create(layout, prims, canvas) -> { drawGrid(g, W, H), drawLabels(g, W, H, colors) }. Grid: logarithmic verticals
        at every 1..9 step of each decade from 20 Hz to 20 kHz (100 / 1k / 10k stronger), horizontals at weight
        +-50 / +-100 % and the centre line. Labels: 100 / 1k / 10k centred at the bottom, weight scale +100 .. -100 at the left.
 WHY    The canvas is a fixed dark surface like a scope (canvas = its grey level 0..1); the weight labels take the colour of the weight curve.
*/

"use strict";

var VERT = [];                                                          // 20, 30 .. 90, 100, 200 .. 10k, 20k
for (var decade = 10; decade <= 10000; decade *= 10) {
    for (var step = 1; step <= 9; step++) if (decade * step >= 20 && decade * step <= 20000) VERT.push(decade * step);
}
var WEIGHTS = [[1, "+100"], [0.5, "+50"], [0, "0"], [-0.5, "-50"], [-1, "-100"]];
var FREQS = [[100, "100"], [1000, "1k"], [10000, "10k"]];

// create(layout, prims, canvas): grid and axis label drawing
function create(layout, prims, canvas) {
    // drawGrid(g, W, H): background and grid lines
    function drawGrid(g, W, H) {
        var i, f, strong;
        g.set_source_rgba(canvas, canvas, canvas, 1);
        g.rectangle(0, 0, W, H);
        g.fill();
        for (i = 0; i < VERT.length; i++) {
            f = VERT[i];
            strong = f === 100 || f === 1000 || f === 10000;
            var c = strong ? 0.322 : 0.216;                               // #525252 / #373737
            prims.vline(g, layout.xOfHz(f, W) - 0.5, H, c, c, c, 1);
        }
        for (i = 0; i < WEIGHTS.length; i++) {
            var v = WEIGHTS[i][0];
            var k = v === 0 ? 0.373 : 0.216;                              // #5f5f5f / #373737
            prims.hline(g, layout.yOfAmount(v, H) - 0.5, W, k, k, k, 1);
        }
    }

    // drawLabels(g, W, H, colors): weight scale (left) and frequency labels (bottom)
    function drawLabels(g, W, H, colors) {
        var i, s;
        g.select_font_face("Ableton Sans Medium Regular");
        g.set_font_size(7.5);
        g.set_source_rgba(colors.curve[0], colors.curve[1], colors.curve[2], 0.85);
        for (i = 0; i < WEIGHTS.length; i++) {
            g.move_to(3, layout.yOfAmount(WEIGHTS[i][0], H) + 2.7);
            g.show_text(WEIGHTS[i][1]);
        }
        g.set_source_rgba(0.604, 0.604, 0.604, 1);                        // #9a9a9a
        for (i = 0; i < FREQS.length; i++) {
            s = FREQS[i][1];
            g.move_to(layout.xOfHz(FREQS[i][0], W) - g.text_measure(s)[0] / 2, H - 3);
            g.show_text(s);
        }
    }

    return { drawGrid: drawGrid, drawLabels: drawLabels };
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
