// overlay_test.js - frequency grid, info icon and the texts / labels near the icon
// What: grid verticals against the log formula x = 8 + 344 * log10(f / 20) / 3 (360 px wide), icon position, alpha and
//       hit area in the top right corner, and no overlap of the range labels with the icon, the gain chip as the only second row text.
// Why:  the grid must read like a logarithmic EQ grid, and texts must never hide under the icon.
// Run:  jsc test/overlay_test.js -- <project root>. Prints "OVERLAY TEST OK".
var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
load(ROOT + "test/mocks.js");
function mod(path) { var m = { exports: {} }; (new Function("module", "exports", read(ROOT + path)))(m, m.exports); return m.exports; }
var fails = [];
function check(c, msg) { if (!c) fails.push(msg); }
var prims = mod("js/core/prims.js"), axes = mod("js/core/axes.js"), nodes = mod("js/model/nodes.js"), layout = mod("js/view/layout.js");
var theme = mod("js/view/theme.js");
var grid = mod("js/view/grid_view.js").create(layout, prims, theme.CANVAS), info = mod("js/view/info_view.js").create(theme.CANVAS);
var curve = mod("js/view/curve_view.js").create(layout, nodes, prims, theme.CANVAS), text = mod("js/view/text_view.js").create(layout, axes);
var edit = mod("js/view/edit.js").create(layout);
var W = 360, H = 125;
var colors = { curve: [0, 1, 1, 1], accent: [1, 0.6, 0, 1], fg: [0.9, 0.9, 0.9, 1], dim: [0.5, 0.5, 0.5, 1], record: [1, 0, 0, 1] };
function words(c) { return c.split(" "); }

// ---- grid: a vertical line at every 1..9 step of each decade from 20 Hz to 20 kHz
var want = [20, 30, 40, 50, 60, 70, 80, 90, 100, 200, 300, 400, 500, 600, 700, 800, 900,
            1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000, 20000];
var g = makeCtx(W, H);
grid.drawGrid(g, W, H);
var vert = {}, hor = [], nVert = 0, nHor = 0, color = 0;
for (var i = 0; i < g.cmds.length; i++) {
    var a = words(g.cmds[i]);
    if (a[0] === "set_source_rgba") color = Number(a[1]);
    if (a[0] !== "move_to") continue;
    var b = words(g.cmds[i + 1]);
    if (Number(a[2]) === 0 && Number(b[2]) === H) { vert[a[1]] = color; nVert++; } else { hor.push(color); nHor++; }
}
check(nVert === want.length, "vertical lines: " + nVert);
check(nHor === 5, "amount lines: " + nHor);
var strong = [], faint = [];
want.forEach(function (f) {
    var x = Math.round(8 + 344 * Math.log(f / 20) / Math.log(1000) - 0.5) + 0.5;
    check(vert[x] !== undefined, "no grid line at " + f + " Hz (x " + x + ")");
    (f === 100 || f === 1000 || f === 10000 ? strong : faint).push(vert[x]);
});
check(Math.min.apply(null, strong) > Math.max.apply(null, faint), "decades stronger: " + strong + " / " + faint);
// grey levels as on a dark EQ display: #525252 decades, #373737 other verticals and weight lines, #5f5f5f centre
check(strong.join() === "0.322,0.322,0.322", "decade grey: " + strong);
check(faint.every(function (c) { return c === 0.216; }), "vertical grey: " + faint);
check(hor.join() === "0.216,0.216,0.373,0.216,0.216", "weight line greys: " + hor);
check(g.cmds.filter(function (c) { return c.indexOf("set_line_width") === 0; }).every(function (c) { return c === "set_line_width 1"; }), "line width 1");
g = makeCtx(W, H);
grid.drawLabels(g, W, H, colors);
var freqText = g.cmds.filter(function (c) { return c.indexOf("show_text ") === 0 && !/^show_text [+\-0]/.test(c); });
check(freqText.join("|") === "show_text 100|show_text 1k|show_text 10k", "labels: " + freqText.join("|"));

// ---- info icon: top right corner, centre (352, 8), radius 5 on a backing disc of radius 7
var ICON = { x: 352, y: 8, r: 7 };
function arcs(c) { return c.cmds.filter(function (s) { return s.indexOf("arc ") === 0; }).map(function (s) { return words(s).slice(1, 4).join(" "); }); }
function alphaOfIcon(hot) {
    var c = makeCtx(W, H);
    info.draw(c, W, H, hot, 0, colors);
    var n = c.cmds.indexOf("arc 352 8 5 0 6.283185");
    for (var i = n; i >= 0; i--) if (c.cmds[i].indexOf("set_source_rgba ") === 0) return Number(words(c.cmds[i])[4]);
    return -1;
}
g = makeCtx(W, H);
info.draw(g, W, H, false, 1, colors);
check(arcs(g).join("|") === "352 8 7|352 8 5|356 4 2", "icon and dot arcs: " + arcs(g).join("|"));
check(alphaOfIcon(false) === 0.8 && alphaOfIcon(true) === 1, "alpha: " + alphaOfIcon(false) + " / " + alphaOfIcon(true));
check(info.hit(352, 8, W, H) && info.hit(345.5, 8, W, H) && info.hit(352, 14.5, W, H), "hit inside the disc");
check(!info.hit(344.5, 8, W, H) && !info.hit(352, 15.5, W, H) && !info.hit(352, 117, W, H), "no hit outside the disc");

// Range High at the right edge stays draggable below the icon
var p = { rangeLoHz: 20, rangeHiHz: 20000, spreadOct: 1 };
for (var k = 1; k <= 6; k++) { p["n" + k + "On"] = 0; p["n" + k + "Type"] = 1; p["n" + k + "Freq"] = 1000; p["n" + k + "Amt"] = 0; p["n" + k + "Width"] = 1; }
var opt = { icon: function (x, y) { return info.hit(x, y, W, H); } };
var below = edit.hit(352, 15.5, W, H, p, 1, opt);
check(edit.hit(352, 8, W, H, p, 1, opt).kind === "icon", "icon on top of the Range High line");
check(below.kind === "range" && below.which === "hi", "Range High below the icon: " + below.kind);

// ---- range labels: never under the icon, at rest or lit (dragged)
function labels(lo, hi, lit) {
    var c = makeCtx(W, H), q = {};
    for (var key in p) q[key] = p[key];
    q.rangeLoHz = lo;
    q.rangeHiHz = hi;
    curve.draw(c, W, H, q, 1, colors, lit);
    return c.cmds.filter(function (s) { return /^rectangle \S+ 1 \S+ 9$/.test(s); }).map(function (s) { var a = words(s); return { x: Number(a[1]), w: Number(a[3]) }; });
}
[[20, 20000, null], [20, 20000, "hi"], [20, 15000, "hi"], [17000, 20000, "lo"], [16000, 18000, "lo"]].forEach(function (c) {
    labels(c[0], c[1], c[2]).forEach(function (l) {
        check(l.x + l.w <= ICON.x - ICON.r, "label under the icon at " + c[0] + " / " + c[1] + ": ends " + (l.x + l.w));
    });
});
var far = labels(20, 1000, null)[1], xk = Math.round(8 + 344 * Math.log(50) / Math.log(1000)) + 0.5;
check(Math.abs(far.x + far.w - (xk - 2)) < 1e-6, "label away from the icon stays next to its line: " + (far.x + far.w) + " / " + (xk - 2));

// ---- second row: the gain chip is its only text (nothing near the icon)
g = makeCtx(W, H);
text.drawStatus(g, W, H, { displayGainDb: 18 }, colors);
var shown = g.cmds.filter(function (c) { return c.indexOf("show_text ") === 0; });
check(shown.join("|") === "show_text Auto +18 dB", "second row texts: " + shown.join("|"));

// ---- range dimming: crossed lines dim what lies outside the band between them
function dimmed(lo, hi) {
    var c = makeCtx(W, H);
    curve.drawDim(c, W, H, { rangeLoHz: lo, rangeHiHz: hi });
    return c.cmds.filter(function (s) { return words(s)[0] === "rectangle"; }).join("|");
}
var dx = function (f) { return 8 + 344 * Math.log(f / 20) / Math.log(1000); };
var rects = dimmed(5000, 1000).split("|").map(function (s) { return words(s).slice(1).map(Number); });
check(rects.length === 2 && rects[0][0] === 0 && Math.abs(rects[0][2] - dx(1000)) < 0.01 &&
    Math.abs(rects[1][0] - dx(5000)) < 0.01 && Math.abs(rects[1][0] + rects[1][2] - W) < 0.01, "crossed dim: " + dimmed(5000, 1000));
check(dimmed(5000, 1000) === dimmed(1000, 5000), "crossed dim = sorted dim");

// ---- weight curve: the node weights are computed again only when a node or the width changed (141 points)
var nWeight = 0;
var counted = mod("js/view/curve_view.js").create(layout, { nodesFrom: nodes.nodesFrom,
    weight: function (list, f) { nWeight++; return nodes.weight(list, f); } }, prims, theme.CANVAS);
function weights(w) { nWeight = 0; counted.draw(makeCtx(w, H), w, H, p, 1, colors, null); return nWeight; }
p.n2On = 1; p.n2Amt = 0.5;
check(weights(W) === 141, "first paint computes the curve: " + nWeight);
check(weights(W) === 0 && weights(W) === 0, "repaint, same nodes and width: " + nWeight);
p.n2Width = 2;
check(weights(W) === 141, "node width changed: " + nWeight);
check(weights(540) === 141, "view width changed: " + nWeight);
check(weights(540) === 0, "repaint at the new width: " + nWeight);

// ---- shared colours: canvas #1e1e1e, fallbacks of Live's dark theme (accent #ffa733, text #e0e0e0, dimmed #8a8a8a)
function bytes(c) { return c.map(function (v) { return Math.round(v * 255); }).join(); }
check(bytes([theme.CANVAS]) === "30", "canvas grey: " + theme.CANVAS);
check(bytes(theme.FALLBACK.accent) === "255,167,51,255" && bytes(theme.FALLBACK.fg) === "224,224,224,255" &&
    bytes(theme.FALLBACK.dim) === "138,138,138,255", "fallback colours: " + JSON.stringify(theme.FALLBACK));
// the views paint the canvas colour they are given (grid background, icon backing, label box and handle fill)
function sources(c) { return c.cmds.filter(function (s) { return s.indexOf("set_source_rgba 0.5 0.5 0.5 ") === 0; }).map(function (s) { return words(s)[4]; }).join(); }
g = makeCtx(W, H); mod("js/view/grid_view.js").create(layout, prims, 0.5).drawGrid(g, W, H);
check(sources(g) === "1", "grid canvas: " + sources(g));
g = makeCtx(W, H); mod("js/view/info_view.js").create(0.5).draw(g, W, H, false, 0, colors);
check(sources(g) === "1", "icon backing: " + sources(g));
p.n3On = 1;
g = makeCtx(W, H); mod("js/view/curve_view.js").create(layout, nodes, prims, 0.5).draw(g, W, H, p, 2, colors, null);
check(sources(g) === "0.92,0.92,0.9,1", "range label boxes, idle handle fill, selected number: " + sources(g));

if (fails.length) { print("OVERLAY TEST FAILED: " + fails.join("; ")); quit(1); }
print("OVERLAY TEST OK");
