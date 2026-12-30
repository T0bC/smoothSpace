// spectrum_view_test.js - js/view/spectrum_view.js (column spectrum, cut areas, output / Delta outline, sidechain)
// What: view choice, output and Delta level formulas against hand-computed dB values, column geometry (lower edge of a
//       cut and upper edge of a boost = output level, sidechain hanging from the top within 45 % of the height), the ducking
//       curve of the Space reduction (own dB scale, gaps between peaks, draw order), the Smooth curve stacked below it, layers present / absent per view and the width of a narrow per-bin notch,
//       cut and reference positions at 44.1 / 48 / 96 kHz (also after a change of rate), the cut readout beside the view.
// Why:  the areas between the input outline and their far edge must show exactly what the audio path removes or adds.
// Run:  jsc test/spectrum_view_test.js -- <project root>. Prints "SPECTRUM VIEW TEST OK".
var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
function load(p) { var m = { exports: {} }; (new Function("module", "exports", read(ROOT + p)))(m, m.exports); return m.exports; }
var layout = load("js/view/layout.js"), F = load("js/model/fft_columns.js"), V = load("js/view/spectrum_view.js");
var fails = [];
function eq(a, b, msg, tol) { if (!(Math.abs(a - b) <= (tol === undefined ? 1e-6 : tol))) fails.push(msg + ": " + a + " != " + b); }
function ok(c, msg) { if (!c) fails.push(msg); }

// view choice
ok(V.viewMode(0, 0) === "normal", "normal"); ok(V.viewMode(0, 1) === "output", "output");
ok(V.viewMode(1, 0) === "delta", "delta"); ok(V.viewMode(1, 1) === "delta", "delta wins");

// formulas: output = in - reduction + gain
eq(V.outputDb(-20, 6, 3), -23, "output cut"); eq(V.outputDb(-20, -4, 0), -16, "output boost");
var SIX = 20 * Math.log10(2);
eq(V.deltaDb(-20, SIX, 0), -20 - SIX, "half removed");          // |1 - 0.5| = 0.5
eq(V.deltaDb(-20, -SIX, 0), -20, "boost by 2: |1 - 2| = 1");
eq(V.deltaDb(-20, SIX, 4), -16 - SIX, "Delta with output gain");
eq(V.deltaDb(-20, 0, 0), -120, "nothing removed = floor"); eq(V.deltaDb(-119, 0.001, 0), -120, "floored");

// sidechain: -78 dB at the top, 0 dB at 45 % of the height
eq(V.sidechainY(-78, 100), 0, "sc floor"); eq(V.sidechainY(-120, 100), 0, "sc below floor");
eq(V.sidechainY(-39, 100), 22.5, "sc half"); eq(V.sidechainY(0, 100), 45, "sc 0 dB"); eq(V.sidechainY(12, 100), 45, "sc limited");

var CC = [0.1, 0.2, 0.3, 1];     // theme colour handed to draw() for the Smooth curve
var W = 360, H = 125, SR = 48000, pxdb = 103 / 66, OFF = 18;
function y(db) { return 6 + 103 * (-(db + OFF) - 4) / 66; }     // hand form of the level axis at H = 125
function fftOf(mainDb, scDb) {
    var f = F.create(layout); f.update(new Float64Array(4096), null, SR, W, 1);
    f.main.fill(mainDb); f.sc.fill(scDb); return f;
}
function reader(o) {
    var r = { displayGainDb: OFF, hasSidechain: !!o.sidechain, referenceDb: new Float64Array(1025).fill(o.S === undefined ? -28 : o.S), smoothCutDb: new Float64Array(1025), spaceRestDb: new Float64Array(1025), duck: new Float64Array(1025) };
    if (o.cs) r.smoothCutDb.fill(o.cs);
    if (o.bs) r.smoothCutDb.fill(-o.bs);
    if (o.cp) r.spaceRestDb.fill(o.cp);
    var dk = o.duck === undefined ? o.cp : o.duck;       // ducking channel: the Space cut unless given
    if (dk) r.duck.fill(dk);
    return r;
}
function L(o, mode, gain, fft) { return V.create(layout).layers(W, H, reader(o), fft || fftOf(-30, -39), SR, mode, gain || 0); }
var X = 100;

var a = L({ cs: 6, cp: 3, sidechain: true }, "normal");
ok(a.x0 === 8 && a.x1 === 352, "columns 8..352");
eq(a.yLine[X], y(-30), "outline = input"); eq(a.ySmooth[X], y(-30) + 6 * pxdb, "smooth cut hangs from the input");
eq(a.yOut[X], y(-39), "lower edge of the cuts = output level"); eq(a.yBoost[X], a.yLine[X], "no boost");
eq(a.yWhite[X], y(-28), "reference line"); eq(a.ySc[X], 0.45 * H / 2, "sidechain at -39 dB");
ok(a.has.smooth && a.has.space && !a.has.boost && a.has.white && a.has.sidechain, "normal layers " + JSON.stringify(a.has));

var b = L({ bs: 4 }, "normal");
eq(b.yLine[X], y(-30), "boost: outline = input"); eq(b.yBoost[X], y(-26), "upper edge of the boost = output level");
eq(b.ySmooth[X], b.yLine[X], "no cut under a boost"); eq(b.yOut[X], b.yLine[X], "cut edge stays on the input");
ok(b.has.boost && !b.has.smooth && !b.has.space && !b.has.sidechain && b.ySc === null, "boost layers " + JSON.stringify(b.has));

var c = L({ bs: 2, cp: 5 }, "normal");       // net 3 dB cut
eq(c.yOut[X], y(-33), "boost under a Space cut: lower edge = output"); eq(c.ySmooth[X], c.yLine[X], "no smooth part");
ok(c.has.space && !c.has.boost, "net cut is no boost");

var n = L({}, "normal");
ok(!n.has.smooth && !n.has.space && !n.has.boost && !n.has.sidechain && n.has.white, "idle layers " + JSON.stringify(n.has));

var o = L({ cs: 6, cp: 3, sidechain: true }, "output", 2);
eq(o.yLine[X], y(-37), "output = input - reduction + gain");
ok(!o.has.smooth && !o.has.space && !o.has.boost && !o.has.white && !o.has.sidechain, "output: outline only " + JSON.stringify(o.has));
var d = L({ cs: SIX, sidechain: true }, "delta", 2);
eq(d.yLine[X], y(-28 - SIX), "delta = removed signal plus gain", 1e-4);
ok(!d.has.smooth && !d.has.space && !d.has.boost && !d.has.white && !d.has.sidechain, "delta: outline only " + JSON.stringify(d.has));
eq(L({}, "delta").yLine[X], H + 4, "nothing removed: outline below the display");

function ctx() {
    var g = { cmds: [] };
    ["move_to", "line_to", "curve_to", "close_path", "fill", "stroke", "set_source", "set_source_rgba", "set_line_width", "set_line_join", "set_line_cap", "set_dash", "save", "restore"]
        .forEach(function (k) { g[k] = function () { g.cmds.push(k + " " + Array.prototype.join.call(arguments, " ")); }; });
    g.stops = [];
    g.pattern_create_linear = function () { var p = { n: 0, add_color_stop_rgba: function () { p.n++; } }; g.stops.push(p); return p; };
    return g;
}
// narrow cut: one bin of the 2048 FFT at 5 kHz (bin 213) stays about one bin wide
var rn = reader({}); rn.smoothCutDb[213] = 9;
var V1 = V.create(layout), e = V1.layers(W, H, rn, fftOf(-30, -39), SR, "normal", 0), deep = [];
for (var x = 0; x < W; x++) if (e.ySmooth[x] - e.yLine[x] > 0.1) deep.push(x);
var at = layout.xOfHz(213 * SR / 2048, W);
ok(deep.length >= 1 && deep.length <= 2 && Math.abs(deep[0] - at) <= 1, "cut columns " + deep.join(",") + " at " + at);
eq(e.ySmooth[deep[0]] - e.yLine[deep[0]], 9 * pxdb, "cut depth", 0.01);
eq(V1.cutAt(deep[0]), 9, "readout: cut at the column"); eq(V1.cutAt(deep[0] + 10), 0, "readout: none beside");
ok(e.has.smooth, "one bin alone is a layer");

// two neighbouring bins in one wide column: the shown cut is that of one bin, never a sum of two bins' parts
function pair(a, b) {
    var r = reader({});
    r.smoothCutDb[427] = a[0]; r.spaceRestDb[427] = a[1]; r.smoothCutDb[428] = b[0]; r.spaceRestDb[428] = b[1];
    var v = V.create(layout), l = v.layers(W, H, r, fftOf(-30, -39), SR, "normal", 0);
    var x = Math.round(layout.xOfHz(427 * SR / 2048, W));
    return { cut: v.cutAt(x), smooth: (l.ySmooth[x] - l.yLine[x]) / pxdb, space: (l.yOut[x] - l.ySmooth[x]) / pxdb,
             boost: (l.yLine[x] - l.yBoost[x]) / pxdb };
}
var p1 = pair([12, 0], [3, 9]);
eq(p1.cut, 12, "two bins of 12 dB: cut 12");
ok((Math.abs(p1.smooth - 12) < 1e-6 && Math.abs(p1.space) < 1e-6) || (Math.abs(p1.smooth - 3) < 1e-6 && Math.abs(p1.space - 9) < 1e-6),
    "smooth and space part of one bin: " + p1.smooth + " " + p1.space);
var p2 = pair([12, 0], [3, 10]);
eq(p2.cut, 13, "the deeper bin wins"); eq(p2.smooth, 3, "its smooth part"); eq(p2.space, 10, "its space part");
var p3 = pair([-8, 0], [3, 1]);
eq(p3.cut, -8, "a boost wins by its size"); eq(p3.boost, 8, "boost area"); eq(p3.smooth, 0, "no smooth cut"); eq(p3.space, 0, "no space cut");

// white reference only where there is signal: full up to 48 dB under the strongest level, gone from 60 dB under it
function white(main, S) { return L({ S: S }, "normal", 0, main); }
function body(top, rest) { var f = fftOf(rest, -39); for (var x = 100; x <= 200; x++) f.main[x] = top; return f; }
var w1 = white(body(-10, -120), -28);       // signal only in columns 100..200, the engine reference runs on everywhere
eq(w1.refAlpha[150], 1, "full on the signal");
ok(w1.refAlpha[30] === 0 && w1.refAlpha[300] === 0, "nothing far from the signal: " + w1.refAlpha[30] + " " + w1.refAlpha[300]);
var ramp = [], x; for (x = 200; x <= 240; x++) ramp.push(w1.refAlpha[x]);
ok(ramp.every(function (v, i) { return i === 0 || (v <= ramp[i - 1] && ramp[i - 1] - v <= 1 / 12 + 1e-9); }) && ramp[40] === 0,
    "fades out at the end: " + ramp.join(","));
var w2 = white(body(-10, -64), -28); eq(w2.refAlpha[300], 0.5, "54 dB under the strongest: half");
eq(white(body(-10, -57), -28).refAlpha[300], 1, "47 dB under: full");
eq(white(body(-10, -71), -28).refAlpha[300], 0, "61 dB under: none");
eq(white(body(-10, -30), -75).refAlpha[150], 0, "reference 65 dB under the strongest: none");
var sil = white(fftOf(-120, -120), -121);
ok(!sil.has.white && sil.refAlpha.every(function (v) { return v === 0; }), "silence: no white line");
eq(white(fftOf(-30, -39), -121).refAlpha[150], 0, "engine floor: none");
// drawing: hidden columns are not in the path, the fade is in the stroke paint
function whiteDraw(f) { var g = ctx(); var r = reader({}); V.create(layout).draw(g, W, H, r, f, SR, "normal", 0, CC); return g; }
var gw = whiteDraw(body(-10, -120));
ok(count(gw, "set_source_rgba") === 0 && count(gw, "stroke") === 2 && gw.stops.length === 2 && count(gw, "line_to") < 344 + 160,
    "faded white line: " + count(gw, "line_to") + " points, " + gw.stops.length + " patterns");
ok(whiteDraw(body(-10, -30)).cmds.indexOf("set_source_rgba 1 1 1 0.4") >= 0, "signal everywhere: plain white stroke");

// drawing: the outline is a polyline that is stroked and never filled
function drawn(o, mode) { var g = ctx(); V.create(layout).draw(g, W, H, reader(o), fftOf(-30, -39), SR, mode, 0, CC); return g; }
function count(g, k) { return g.cmds.filter(function (s) { return s.indexOf(k + " ") === 0; }).length; }
var go = drawn({ cs: 6, sidechain: true }, "output");
ok(count(go, "fill") === 0 && count(go, "stroke") === 1 && count(go, "curve_to") === 0, "output: one stroke, no fill, no splines");
ok(count(go, "line_to") === 344 && count(go, "move_to") === 1, "one point per column: " + count(go, "line_to"));
var gn = drawn({ cs: 6, cp: 3, sidechain: true }, "normal");
ok(count(gn, "fill") === 5, "sidechain, ducking, smooth, space and Smooth curve fills: " + count(gn, "fill"));
ok(gn.stops.every(function (p) { return p.n <= 62; }), "gradient stops limited");
ok(count(drawn({}, "normal"), "fill") === 0, "empty layers skipped");

// ducking curve map: 0 dB on the centre line, 12 dB at 2/3 of the amplitude (H / 2 - 10), clamped at its lower end (18 dB)
[[125, 62.5, 80, 97.5, 115], [149, 74.5, 96, 117.5, 139]].forEach(function (t) {
    var h = t[0];
    eq(V.duckY(0, h, layout), t[1], "duck 0 dB, H " + h); eq(V.duckY(6, h, layout), t[2], "duck 6 dB, H " + h);
    eq(V.duckY(12, h, layout), t[3], "duck 12 dB, H " + h); eq(V.duckY(18, h, layout), t[4], "duck 18 dB, H " + h);
    eq(V.duckY(40, h, layout), t[4], "duck clamp, H " + h); eq(V.duckY(-3, h, layout), t[1], "duck never above 0, H " + h);
});

// the curve follows the band reduction even where the track has no energy (all columns at the FFT floor but one)
var gap = fftOf(-120, -39); gap.main[X] = -10;
var k = L({ cp: 6, sidechain: true }, "normal", 0, gap), bad = 0;
for (var x = k.x0; x <= k.x1; x++) if (!(k.yDuck && Math.abs(k.yDuck[x] - 80) < 1e-6)) bad++;
ok(bad === 0 && k.has.duck, "continuous curve between peaks, wrong columns: " + bad);
[["normal", 0, false], ["normal", 0.04, false], ["output", 6, false], ["delta", 6, false], ["normal", 0.06, true]].forEach(function (t) {
    var m = L({ cp: t[1], sidechain: true }, t[0]);
    ok(!!m.has.duck === t[2] && !!m.yDuck === t[2], "duck layer in " + t[0] + " at " + t[1] + " dB");
});

// the curve reads the ducking channel, the cut areas read the two cut channels: Smooth and Space at Max Cut, where
// channel 2 keeps only 3 dB of an 8 dB Space reduction
var cl = L({ cs: 9, cp: 3, duck: 8, sidechain: true }, "normal");
eq(cl.yDuck[X], 62.5 + 35 * 8 / 12, "duck curve shows the full Space reduction");
eq(cl.ySmooth[X], y(-30) + 9 * pxdb, "smooth area from the cut channel"); eq(cl.yOut[X], y(-42), "cut areas end at 12 dB");
var cz = L({ cs: 12, duck: 8, sidechain: true }, "normal");
ok(cz.has.duck && !cz.has.space && cz.yDuck !== null, "duck layer without a Space area");

// drawing: sidechain below the ducking fill and outline, the track outline on top; outline only over the reduced range
function ducked() {
    var r = reader({ sidechain: true });
    for (var i = 30; i <= 90; i++) r.spaceRestDb[i] = r.duck[i] = 6;
    var g = ctx(); V.create(layout).draw(g, W, H, r, fftOf(-30, -39), SR, "normal", 0, CC); return g;
}
var gd = ducked(), violet = "set_source_rgba " + [185 / 255, 162 / 255, 230 / 255].join(" ") + " ";
function at1(c) { return gd.cmds.indexOf(c); }
var scFill = at1(violet + "0.1"), scLine = at1(violet + "0.45"), dFill = at1(violet + "0.35"), dLine = at1(violet + "0.95");
ok(scFill >= 0 && scLine > scFill && dFill > scLine && dLine > dFill, "order and alphas " + [scFill, scLine, dFill, dLine].join(","));
ok(gd.cmds[dFill + 1] === "fill " && gd.cmds[scFill + 1] === "fill ", "both are fills");
ok(gd.cmds[dLine + 1] === "set_line_width 1.5" && gd.cmds[dLine + 2] === "stroke ", "1.5 px duck outline");
var last = gd.cmds.map(function (s) { return s.split(" ")[0]; }).lastIndexOf("set_source");
ok(last > dLine, "track outline drawn after the ducking curve");
var pts = [];
for (var j = dLine - 1; j > dFill + 1; j--) {
    var c = gd.cmds[j].split(" ");
    if (c[0] !== "move_to" && c[0] !== "line_to") break;
    pts.push([+c[1], +c[2]]);
}
var lo = layout.xOfHz(29 * SR / 2048, W), hi = layout.xOfHz(91 * SR / 2048, W);
ok(pts.length > 20 && pts.every(function (p) { return p[1] > 62.5 + 0.1 && p[0] > lo && p[0] < hi; }),
    "duck outline only where reduced: " + pts.length + " points, x " + lo + ".." + hi);

// Smooth curve: on the ducking curve's scale (centre line 62.5 at H 125, 35 px per 12 dB). The Smooth part is stacked
// below the ducking curve, so the lower edge is the total reduction; a boost rises above the centre line
[[{ cs: 6 }, 62.5, 80, "cut alone"],
 [{ cs: 3, cp: 6, sidechain: true }, 80, 88.75, "cut below Space, edge = 9 dB total"],
 [{ cs: 9, cp: 3, duck: 8, sidechain: true }, 62.5 + 70 / 3, 97.5, "8 dB ducking, 12 dB total"],
 [{ bs: 6 }, 62.5, 45, "boost above the centre line"],
 [{ bs: 6, duck: 4, sidechain: true }, 62.5, 45, "a boost starts at the centre line"],
 [{ cs: 30 }, 62.5, 115, "cut clamped at 18 dB"],
 [{ bs: 30 }, 62.5, 10, "boost clamped at 18 dB"]].forEach(function (t) {
    var m = L(t[0], "normal");
    ok(m.has.smoothCurve === true && !!m.yCutBase && !!m.yCutEdge, t[3] + ": layer present");
    if (m.yCutBase) { eq(m.yCutBase[X], t[1], t[3] + ": base"); eq(m.yCutEdge[X], t[2], t[3] + ": edge"); }
});
[[{ cs: 0.04 }, "normal", false], [{ cs: 0.06 }, "normal", true], [{ bs: 0.06 }, "normal", true], [{}, "normal", false],
 [{ cp: 6, sidechain: true }, "normal", false], [{ cs: 6 }, "output", false], [{ cs: 6 }, "delta", false]].forEach(function (t) {
    var m = L(t[0], t[1]);
    ok(m.has.smoothCurve === t[2] && !!m.yCutEdge === t[2] && !!m.yCutBase === t[2], "Smooth curve layer " + JSON.stringify(t));
});
eq(V.reductionY(-9, 125, layout), 36.25, "signed map: boost"); eq(V.reductionY(9, 125, layout), 88.75, "signed map: cut");

// drawing: the given colour, fill 0.35 and 1.5 px outline 0.95, after the input outline; outline only where Smooth acts
function curved() {
    var r = reader({ sidechain: true, cp: 6 });
    for (var i = 30; i <= 90; i++) r.smoothCutDb[i] = 3;
    var g = ctx(); V.create(layout).draw(g, W, H, r, fftOf(-30, -39), SR, "normal", 0, CC); return g;
}
var gs = curved(), sFill = gs.cmds.indexOf("set_source_rgba 0.1 0.2 0.3 0.35"), sLine = gs.cmds.indexOf("set_source_rgba 0.1 0.2 0.3 0.95");
var outlineAt = gs.cmds.map(function (s) { return s.split(" ")[0]; }).lastIndexOf("set_source");
ok(outlineAt >= 0 && sFill > outlineAt && sLine > sFill, "Smooth curve drawn after the input outline " + [outlineAt, sFill, sLine].join(","));
ok(gs.cmds[sFill + 1] === "fill " && gs.cmds[sLine + 1] === "set_line_width 1.5" && gs.cmds[sLine + 2] === "stroke ", "fill and 1.5 px outline");
var spts = [];
for (var j = sLine - 1; j > sFill + 1; j--) {
    var c = gs.cmds[j].split(" ");
    if (c[0] !== "move_to" && c[0] !== "line_to") break;
    spts.push([+c[1], +c[2]]);
}
var slo = layout.xOfHz(29 * SR / 2048, W), shi = layout.xOfHz(91 * SR / 2048, W);
ok(spts.length > 20 && spts.every(function (p) { return p[1] > 80 + 0.1 && p[0] > slo && p[0] < shi; }),
    "Smooth outline only where Smooth acts: " + spts.length + " points, x " + slo + ".." + shi);

// bell(sr, hz, height): per-bin table (bin k = k x sr / 2048) with a bell about a third of an octave wide at hz
function bell(sr, hz, height) {
    var t = new Float64Array(1025);
    for (var k = 1; k < 1025; k++) { var o = Math.log2(k * sr / 2048 / hz) / 0.15; t[k] = height * Math.exp(-0.5 * o * o); }
    return t;
}
// deepest(a, b, x0, x1): column with the largest b - a
function deepest(a, b) { var p = 8; for (var x = 9; x <= 352; x++) if (b[x] - a[x] > b[p] - a[p]) p = x; return p; }
// one view through several rates at one width: Smooth cut, Space cut, ducking curve, boost and reference at 3 kHz
var vr = V.create(layout), flatFft = fftOf(-30, -39), want = layout.xOfHz(3000, W);
[48000, 44100, 96000, 48000].forEach(function (sr) {
    // at(x, what): the column is within 1.5 px of 3 kHz
    function near(x, what) { ok(Math.abs(x - want) <= 1.5, sr + " Hz: " + what + " at column " + x + " != " + want); }
    var r = reader({}); r.smoothCutDb = bell(sr, 3000, 6);
    var l = vr.layers(W, H, r, flatFft, sr, "normal", 0);
    near(deepest(l.yLine, l.ySmooth), "Smooth cut");
    eq(vr.cutAt(Math.round(want)), 6, sr + " Hz: cut readout at 3 kHz", 0.3);
    r = reader({}); r.spaceRestDb = bell(sr, 3000, 6); r.duck = bell(sr, 3000, 6);
    l = vr.layers(W, H, r, flatFft, sr, "normal", 0);
    near(deepest(l.ySmooth, l.yOut), "Space cut");
    near(deepest(new Float64Array(W), l.yDuck), "ducking curve");
    r = reader({}); r.smoothCutDb = bell(sr, 3000, -6);
    l = vr.layers(W, H, r, flatFft, sr, "normal", 0);
    near(deepest(l.yBoost, l.yLine), "boost");
    r = reader({}); var rise = bell(sr, 3000, 12); for (var k = 0; k < 1025; k++) r.referenceDb[k] = -40 + rise[k];
    l = vr.layers(W, H, r, flatFft, sr, "normal", 0);
    near(deepest(l.yWhite, new Float64Array(W)), "reference line");
});
// cut readout beside the view: the value of the first / last column
var vc = V.create(layout);
eq(vc.cutAt(-20), 0, "readout before the first layers()");
var re = reader({});
for (var k = 0; k < 1025; k++) re.smoothCutDb[k] = k * SR / 2048 < 1000 ? 4 : 7;
vc.layers(W, H, re, fftOf(-30, -39), SR, "normal", 0);
[-1, -0.6, -50, -100000].forEach(function (x) { eq(vc.cutAt(x), 4, "readout left of the view at " + x); });
[W, W - 0.4, W + 50, 100000].forEach(function (x) { eq(vc.cutAt(x), 7, "readout right of the view at " + x); });

// the opacity of the cut and boost areas follows the current frame, not the deepest one seen
function alphas(v, o) {
    var g = ctx(), seen = [];
    g.pattern_create_linear = function () { return { add_color_stop_rgba: function (at, r, gr, b, a) { seen.push(a); } }; };
    v.draw(g, W, H, reader(o), fftOf(-30, -39), SR, "normal", 0, CC); return seen.join();
}
[[{ cs: 9, cp: 9 }, { cs: 0.3, cp: 0.3 }], [{ bs: 9 }, { bs: 0.3 }]].forEach(function (t) {
    var used = V.create(layout), clean = V.create(layout); alphas(used, t[0]); alphas(clean, t[1]);    // both have drawn once
    ok(alphas(used, t[1]) === alphas(clean, t[1]), "opacity after a deeper frame " + JSON.stringify(t[0]));
});
// column arrays and band positions are rebuilt only for a new width (bandAtX runs once per column then)
var nBandAt = 0, spy = {};
Object.keys(layout).forEach(function (key) { spy[key] = layout[key]; });
spy.stopAtX = function (x, w) { nBandAt++; return layout.stopAtX(x, w); };
var vs = V.create(spy), wide = fftOf(-30, -39);
function built(w) { nBandAt = 0; vs.layers(w, H, reader({}), wide, SR, "normal", 0); return nBandAt; }
ok(built(W) === W, "first frame builds the columns: " + nBandAt);
ok(built(W) === 0 && built(W) === 0, "same width: nothing rebuilt: " + nBandAt);
wide.update(new Float64Array(4096), null, SR, 300, 1);
ok(built(300) === 300, "new width: rebuilt: " + nBandAt);
ok(built(300) === 0, "new width again: nothing rebuilt: " + nBandAt);

if (fails.length) { print("SPECTRUM VIEW TEST FAILED: " + fails.join("; ")); quit(1); }
print("SPECTRUM VIEW TEST OK");
