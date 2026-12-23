/*
 paths.js  --  smooth paths through band points (Catmull-Rom as cubic curves)

 WHAT   along(g, xs, ys, n) continues the current path from point 0 through every point to point n - 1;
        back(g, xs, ys, n) continues it from point n - 1 back to point 0 (line to the last point first).
 WHY    Spectrum lines and cut shapes are one smooth path each, never per-pixel strips.
*/

"use strict";

// seg(g, xs, ys, i, j, a, b): cubic from point i to point j, a / b = the neighbours before i and after j
function seg(g, xs, ys, a, i, j, b) {
    g.curve_to(xs[i] + (xs[j] - xs[a]) / 6, ys[i] + (ys[j] - ys[a]) / 6,
               xs[j] - (xs[b] - xs[i]) / 6, ys[j] - (ys[b] - ys[i]) / 6, xs[j], ys[j]);
}

// along(g, xs, ys, n): forward through all points (the current point is point 0)
function along(g, xs, ys, n) {
    for (var i = 0; i < n - 1; i++) seg(g, xs, ys, Math.max(0, i - 1), i, i + 1, Math.min(n - 1, i + 2));
}

// back(g, xs, ys, n): line to point n - 1, then backwards to point 0
function back(g, xs, ys, n) {
    g.line_to(xs[n - 1], ys[n - 1]);
    for (var i = n - 1; i > 0; i--) seg(g, xs, ys, Math.min(n - 1, i + 1), i, i - 1, Math.max(0, i - 2));
}

if (typeof module !== "undefined") {
    module.exports = { along: along, back: back };
}
