/*
 spectrum_view.js  --  spectrum outline, cut areas and sidechain of the display, one point per pixel column

 WHAT   create(layout) -> { layers(W, H, reader, fft, sampleRate, mode, outGainDb), draw(g, ...same), cutAt(x) }.
        draw() takes one more argument, curveColor = [r, g, b, a] of the theme (Smooth curve).
        fft = converter of js/model/fft_columns.js (main / sc = dB per column, engine scale), reader =
        js/model/spectrum_reader.js (referenceDb, smoothCutDb and spaceRestDb per bin of the 2048-point FFT, hasSidechain,
        display offset displayGainDb). layers() returns the y values per column and which layers exist; cutAt(x) = the total cut
        in dB of column x as of the last layers() call.
 VIEWS  viewMode(delta, viewOut): Delta wins over the output view.
        normal  bottom to top: sidechain hanging from the top edge (faint violet), violet ducking curve (Space
                reduction, dipping from the centre line, own dB scale: 12 dB = 2/3 of the amplitude), Smooth cut hanging from the input outline
                in the frequency hues, violet Space cut below it, boost above the outline (hue, half alpha), thin white
                reference line (only where there is signal), input outline (not filled), Smooth curve. The far edge of the cut and
                boost areas is the output level.
                Smooth curve (theme colour, ducking dB scale): the cut stacked below the ducking curve, so its lower edge is
                the total reduction; a boost rises above the centre line. Outline only where the two edges differ.
        output  outline of input - reduction + output gain.
        delta   outline of the removed signal: input + 20 log10|1 - 10^(-reduction / 20)| + output gain.
 WHITE  The reference runs on where the track has nothing, so it is drawn by level: the quieter of the reference and the
        input within 1/6 octave, against the loudest column: full down to -48 dB, gone from -60 dB; none at the engine's
        floor. Ends fade over 12 columns.
 WHY    Colour appears only where the device works; polylines and one path per layer keep many instances cheap. The
        depth of a cut follows the bins; its opacity has one gradient stop per 1/6 octave. These colours are data colours, not theme colours.
*/

"use strict";

// frequency hues, 10 stops evenly spaced on the log axis 20 Hz .. 20 kHz
var HUES = ["#ff4d5e", "#ff8a3d", "#ffc23d", "#b6f04a", "#3ee08f", "#2fd4c8", "#3cb8ff", "#5b7cff", "#9b6bff", "#d36bff"];
var VIOLET = [185 / 255, 162 / 255, 230 / 255];     // #b9a2e6: Space cut and sidechain
var FLOOR_DB = -120;
var SC_FLOOR_DB = -78, SC_HEIGHT = 0.45;            // sidechain: -78 dB at the top, 0 dB at 45 % of the height
var SEEN_DB = 0.05;                                 // shallower layers are not drawn
var DUCK_FULL_DB = 18;                              // ducking curve: this depth reaches the lower amplitude end
var WHITE_RANGE_DB = 60, WHITE_FADE_DB = 12;        // reference line: gone this far under the loudest column, fade width
var WHITE_NEAR_OCT = 1 / 6, WHITE_TAPER = 12;       // signal "near" a column; columns of the fade at an end
var ENGINE_FLOOR_DB = -119, SIGNAL_DB = -110;       // reference / input at or below = nothing there

// hex(h): "#rrggbb" -> [r, g, b] 0..1
function hex(h) {
    return [parseInt(h.substr(1, 2), 16) / 255, parseInt(h.substr(3, 2), 16) / 255, parseInt(h.substr(5, 2), 16) / 255];
}
var HUE_RGB = HUES.map(hex);

// hueAt(t): interpolated hue at position t 0..1
function hueAt(t) {
    var u = Math.max(0, Math.min(1, t)) * (HUE_RGB.length - 1);
    var i = Math.min(HUE_RGB.length - 2, Math.floor(u)), f = u - i, a = HUE_RGB[i], b = HUE_RGB[i + 1];
    return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

// cutAlpha(c): opacity of a cut of c dB
function cutAlpha(c) { return Math.min(1, c / 0.6) * Math.max(0.25, Math.min(0.85, c / 9)); }

// viewMode(delta, viewOut): "delta", "output" or "normal"
function viewMode(delta, viewOut) { return delta ? "delta" : (viewOut ? "output" : "normal"); }

// outputDb(inDb, redDb, gainDb): level after a reduction (negative = boost) and the output gain
function outputDb(inDb, redDb, gainDb) { return inDb - redDb + gainDb; }

// deltaDb(inDb, redDb, gainDb): level of the removed signal, input times |1 - gain of the reduction|
function deltaDb(inDb, redDb, gainDb) {
    var k = Math.abs(1 - Math.pow(10, -redDb / 20));
    return k > 0 ? Math.max(FLOOR_DB, inDb + 20 * Math.log(k) / Math.LN10 + gainDb) : FLOOR_DB;
}

// sidechainY(db, H): y of a sidechain level, hanging from the top edge
function sidechainY(db, H) { return Math.max(0, Math.min(1, 1 - db / SC_FLOOR_DB)) * SC_HEIGHT * H; }

// reductionY(db, H, layout): y of a reduction (negative = boost) on the curve scale, 0 dB on the centre line, 12 dB
// at 2/3 of the amplitude
function reductionY(db, H, layout) { return layout.yOfAmount(-Math.max(-1, Math.min(1, db / DUCK_FULL_DB)), H); }

// duckY(db, H, layout): y of the ducking curve for a Space reduction, never above the centre line
function duckY(db, H, layout) { return reductionY(Math.max(0, db), H, layout); }

// createState(layout): the column arrays, band positions and layer record of one view, rebuilt only for a new width.
// data = what layers() returns; max = deepest value per layer of the current frame.
function createState(layout) {
    var B = layout.ALPHA_STOPS, cacheW = -1;
    var s = {
        B: B, bandX: new Float64Array(B), bandHue: [], hueGrad: null,
        band: null, smoothCutDb: null, spaceRestDb: null, duckDb: null, totalCutDb: null, ref: null, near: null, refAlpha: null,
        smoothAlpha: new Float64Array(B), spaceAlpha: new Float64Array(B), boostAlpha: new Float64Array(B),
        max: { smooth: 0, space: 0, boost: 0, duck: 0, curve: false },
        data: {
            x0: 0, x1: 0, refAlpha: null, yLine: null, ySmooth: null, yOut: null, yBoost: null, yWhite: null, ySc: null, yDuck: null,
            yCutBase: null, yCutEdge: null,
            has: { smooth: false, space: false, boost: false, white: false, sidechain: false, duck: false, smoothCurve: false }
        },
        scBuf: null, white: null, duckBuf: null,
        baseBuf: null, edgeBuf: null, duckSeen: null, curveSeen: null    // Seen: 1 = column gets an outline
    };

    // prepare(W): column arrays and band positions for this width
    s.prepare = function (W) {
        if (W === cacheW) return;
        cacheW = W;
        s.hueGrad = null;
        s.band = new Int32Array(W);
        s.smoothCutDb = new Float64Array(W); s.spaceRestDb = new Float64Array(W); s.duckDb = new Float64Array(W); s.totalCutDb = new Float64Array(W);
        s.ref = new Float64Array(W); s.near = new Float64Array(W); s.refAlpha = new Float64Array(W);
        var d = s.data;
        d.refAlpha = s.refAlpha;
        d.yLine = new Float64Array(W); d.ySmooth = new Float64Array(W); d.yOut = new Float64Array(W);
        d.yBoost = new Float64Array(W); s.white = new Float64Array(W); s.scBuf = new Float64Array(W);
        s.duckBuf = new Float64Array(W);
        s.baseBuf = new Float64Array(W); s.edgeBuf = new Float64Array(W);
        s.duckSeen = new Uint8Array(W); s.curveSeen = new Uint8Array(W);
        d.x0 = layout.PAD; d.x1 = W - layout.PAD;
        for (var x = 0; x < W; x++) s.band[x] = layout.stopAtX(x, W);
        for (var i = 0; i < B; i++) {
            s.bandX[i] = layout.xOfHz(layout.stopHz(i), W);
            s.bandHue[i] = hueAt(Math.log(layout.stopHz(i) / layout.F_MIN) / Math.log(layout.F_MAX / layout.F_MIN));
        }
    };

    return s;
}

// whiteAlpha(s, main, W, layout): opacity 0..1 of the reference line per column, from the reference in s.ref[];
// true = any visible
function whiteAlpha(s, main, W, layout) {
    var x, k, any = false, top = FLOOR_DB, step = 1 / WHITE_TAPER, x0 = s.data.x0, x1 = s.data.x1;
    var ref = s.ref, near = s.near, refAlpha = s.refAlpha;
    var half = Math.max(1, Math.round(WHITE_NEAR_OCT * (x1 - x0) * Math.LN2 / Math.log(layout.F_MAX / layout.F_MIN)));
    for (x = x0; x <= x1; x++) if (main[x] > top) top = main[x];
    for (x = x0; x <= x1; x++) {
        var n = FLOOR_DB, end = Math.min(x1, x + half);
        for (k = Math.max(x0, x - half); k <= end; k++) if (main[k] > n) n = main[k];
        near[x] = n;
        refAlpha[x] = (n > SIGNAL_DB && ref[x] > ENGINE_FLOOR_DB) ?
            Math.max(0, Math.min(1, (Math.min(n, ref[x]) - top + WHITE_RANGE_DB) / WHITE_FADE_DB)) : 0;
    }
    for (x = x0 + 1; x <= x1; x++) if (refAlpha[x] > refAlpha[x - 1] + step) refAlpha[x] = refAlpha[x - 1] + step;
    for (x = x1 - 1; x >= x0; x--) if (refAlpha[x] > refAlpha[x + 1] + step) refAlpha[x] = refAlpha[x + 1] + step;
    for (x = x0; x <= x1; x++) if (refAlpha[x] > 0) any = true;
    return any;
}

// cutsToColumns(s, r, fft, binHz, W): the per-bin cuts and the ducking curve as one value per column
function cutsToColumns(s, r, fft, binHz, W) {
    fft.pairToColumns(r.smoothCutDb, r.spaceRestDb, binHz, s.smoothCutDb, s.spaceRestDb, W);       // one bin per column: the sum is a real cut
    fft.dispToColumns(r.duck, binHz, s.duckDb, W, true);
    for (var x = 0; x < W; x++) s.totalCutDb[x] = s.smoothCutDb[x] + s.spaceRestDb[x];
}

// levelY(db, H, gainDb, layout): y on the level axis, held just below the display
function levelY(db, H, gainDb, layout) { return Math.min(H + 4, layout.yOfDb(db, H, gainDb)); }

// outlineColumns(s, main, H, gainDb, mode, outGainDb, layout): yLine of the output / Delta view
function outlineColumns(s, main, H, gainDb, mode, outGainDb, layout) {
    var total = s.totalCutDb, yLine = s.data.yLine;
    for (var x = s.data.x0; x <= s.data.x1; x++) {
        yLine[x] = levelY(mode === "output" ? outputDb(main[x], total[x], outGainDb) : deltaDb(main[x], total[x], outGainDb), H, gainDb, layout);
    }
}

// curveColumns(s, H, layout): ducking curve and Smooth curve edges of every column
function curveColumns(s, H, layout) {
    var duckDb = s.duckDb, totalDb = s.totalCutDb, duckBuf = s.duckBuf, duckSeen = s.duckSeen;
    var baseBuf = s.baseBuf, edgeBuf = s.edgeBuf, curveSeen = s.curveSeen, maxDuck = 0, anyCurve = false;
    for (var x = s.data.x0, x1 = s.data.x1; x <= x1; x++) {
        var duck = duckDb[x], total = totalDb[x];
        duckBuf[x] = duckY(duck, H, layout);
        if (duck > maxDuck) maxDuck = duck;
        duckSeen[x] = duck >= SEEN_DB ? 1 : 0;
        var base = total >= 0 ? Math.max(0, duck) : 0;
        var edge = total >= 0 ? Math.max(base, total) : total;
        baseBuf[x] = reductionY(base, H, layout);
        edgeBuf[x] = reductionY(edge, H, layout);
        curveSeen[x] = Math.abs(edge - base) >= SEEN_DB ? 1 : 0;
        if (curveSeen[x]) anyCurve = true;
    }
    s.max.duck = maxDuck;
    s.max.curve = anyCurve;
}

// normalColumns(s, fft, H, gainDb, sc, layout): outline and area edges of every column of the normal view, the deepest
// cut per band (in the Alpha arrays) and per layer (s.max)
function normalColumns(s, fft, H, gainDb, sc, layout) {
    var d = s.data, main = fft.main, totalDb = s.totalCutDb, smoothDb = s.smoothCutDb, ref = s.ref, white = s.white;
    var yLine = d.yLine, ySmooth = d.ySmooth, yOut = d.yOut, yBoost = d.yBoost, band = s.band;
    var smoothAlpha = s.smoothAlpha, spaceAlpha = s.spaceAlpha, boostAlpha = s.boostAlpha;
    var maxSmooth = 0, maxSpace = 0, maxBoost = 0;
    for (var x = d.x0, x1 = d.x1; x <= x1; x++) {
        var input = main[x], total = totalDb[x];
        var cut = Math.max(total, 0), boost = Math.max(-total, 0);
        var smooth = Math.min(cut, Math.max(smoothDb[x], 0)), space = cut - smooth;
        yLine[x] = levelY(input, H, gainDb, layout);
        ySmooth[x] = levelY(input - smooth, H, gainDb, layout);
        yOut[x] = levelY(input - cut, H, gainDb, layout);
        yBoost[x] = levelY(input + boost, H, gainDb, layout);
        white[x] = levelY(ref[x], H, gainDb, layout);
        var b = band[x];
        if (smooth > smoothAlpha[b]) smoothAlpha[b] = smooth;
        if (space > spaceAlpha[b]) spaceAlpha[b] = space;
        if (boost > boostAlpha[b]) boostAlpha[b] = boost;
        if (smooth > maxSmooth) maxSmooth = smooth;
        if (space > maxSpace) maxSpace = space;
        if (boost > maxBoost) maxBoost = boost;
        if (sc) s.scBuf[x] = sidechainY(fft.sc[x], H);
    }
    s.max.smooth = maxSmooth;
    s.max.space = maxSpace;
    s.max.boost = maxBoost;
}

// markLayers(s, normal, sc, anyWhite): which layers exist and their column arrays (null = none)
function markLayers(s, normal, sc, anyWhite) {
    var d = s.data, has = d.has, max = s.max;
    d.yWhite = normal ? s.white : null;
    d.ySc = sc ? s.scBuf : null;
    has.smooth = max.smooth >= SEEN_DB;
    has.space = max.space >= SEEN_DB;
    has.boost = max.boost >= SEEN_DB;
    has.white = anyWhite;
    has.sidechain = sc;
    has.duck = max.duck >= SEEN_DB;
    d.yDuck = has.duck ? s.duckBuf : null;
    has.smoothCurve = normal && max.curve;
    d.yCutBase = has.smoothCurve ? s.baseBuf : null;
    d.yCutEdge = has.smoothCurve ? s.edgeBuf : null;
}

// bandOpacity(s): depth per band -> opacity per gradient stop
function bandOpacity(s) {
    for (var b = 0; b < s.B; b++) {
        s.smoothAlpha[b] = cutAlpha(s.smoothAlpha[b]);
        s.spaceAlpha[b] = cutAlpha(s.spaceAlpha[b]);
        s.boostAlpha[b] = 0.5 * cutAlpha(s.boostAlpha[b]);
    }
}

// line(g, d, ys): polyline through the columns d.x0..d.x1
function line(g, d, ys) {
    g.move_to(d.x0, ys[d.x0]);
    for (var x = d.x0 + 1; x <= d.x1; x++) g.line_to(x, ys[x]);
}

// area(g, s, W, top, bottom, al, rgb): area between two column curves, one gradient with alpha per band;
// rgb = fixed colour, null = the band hue
function area(g, s, W, top, bottom, al, rgb) {
    var p = g.pattern_create_linear(0, 0, W, 0), c = rgb || s.bandHue[0], i, x, d = s.data;
    p.add_color_stop_rgba(0, c[0], c[1], c[2], al[0]);
    for (i = 0; i < s.B; i++) {
        c = rgb || s.bandHue[i];
        p.add_color_stop_rgba(s.bandX[i] / W, c[0], c[1], c[2], al[i]);
    }
    p.add_color_stop_rgba(1, c[0], c[1], c[2], al[s.B - 1]);
    line(g, d, top);
    for (x = d.x1; x >= d.x0; x--) g.line_to(x, bottom[x]);
    g.close_path();
    g.set_source(p);
    g.fill();
}

// whiteLine(g, d, W): the reference line; columns without signal are left out, the fade sits in the stroke paint
function whiteLine(g, d, W) {
    var ys = d.yWhite, refAlpha = d.refAlpha, x, on = false, solid = true;
    for (x = d.x0; x <= d.x1; x++) if (refAlpha[x] < 1) { solid = false; break; }
    if (solid) {
        line(g, d, ys);
        g.set_source_rgba(1, 1, 1, 0.4);
    } else {
        var grad = g.pattern_create_linear(0, 0, W, 0);
        for (x = d.x0; x <= d.x1; x++) {
            if (x === d.x0 || x === d.x1 || refAlpha[x] !== refAlpha[x - 1] || refAlpha[x] !== refAlpha[x + 1]) grad.add_color_stop_rgba(x / W, 1, 1, 1, 0.4 * refAlpha[x]);
            if (refAlpha[x] > 0 || (x > d.x0 && refAlpha[x - 1] > 0) || (x < d.x1 && refAlpha[x + 1] > 0)) {
                if (on) g.line_to(x, ys[x]); else g.move_to(x, ys[x]);
                on = true;
            } else on = false;
        }
        g.set_source(grad);
    }
    g.set_line_width(1);
    g.stroke();
}

// sidechain(g, d): light violet fill from the top edge and an outline where there is signal
function sidechain(g, d) {
    var ys = d.ySc, x, on = false;
    g.move_to(d.x0, 0);
    for (x = d.x0; x <= d.x1; x++) g.line_to(x, ys[x]);
    g.line_to(d.x1, 0);
    g.close_path();
    g.set_source_rgba(VIOLET[0], VIOLET[1], VIOLET[2], 0.10);
    g.fill();
    for (x = d.x0; x <= d.x1; x++) {
        if (ys[x] > 0) {
            if (on) g.line_to(x, ys[x]); else g.move_to(x, ys[x]);
            on = true;
        } else on = false;
    }
    g.set_source_rgba(VIOLET[0], VIOLET[1], VIOLET[2], 0.45);
    g.set_line_width(1);
    g.stroke();
}

// outline(g, d, ys, seen, c): 1.5 px polyline in colour c through the columns marked in seen[], broken in between
function outline(g, d, ys, seen, c) {
    var x, on = false;
    for (x = d.x0; x <= d.x1; x++) {
        if (seen[x]) {
            if (on) g.line_to(x, ys[x]); else g.move_to(x, ys[x]);
            on = true;
        } else on = false;
    }
    g.set_source_rgba(c[0], c[1], c[2], 0.95);
    g.set_line_width(1.5);
    g.stroke();
}

// ducking(g, s, H, layout): violet area from the centre line down to the curve, outline only where something is reduced
function ducking(g, s, H, layout) {
    var d = s.data, ys = d.yDuck, y0 = duckY(0, H, layout), x;
    g.move_to(d.x0, y0);
    for (x = d.x0; x <= d.x1; x++) g.line_to(x, ys[x]);
    g.line_to(d.x1, y0);
    g.close_path();
    g.set_source_rgba(VIOLET[0], VIOLET[1], VIOLET[2], 0.35);
    g.fill();
    outline(g, d, ys, s.duckSeen, VIOLET);
}

// smoothCurve(g, s, c): area of the Smooth cut / boost between its two edges in colour c, outline where they differ
function smoothCurve(g, s, c) {
    var d = s.data, base = d.yCutBase, edge = d.yCutEdge, x;
    line(g, d, base);
    for (x = d.x1; x >= d.x0; x--) g.line_to(x, edge[x]);
    g.close_path();
    g.set_source_rgba(c[0], c[1], c[2], 0.35);
    g.fill();
    outline(g, d, edge, s.curveSeen, c);
}

// areas(g, s, W): the cut areas below the input outline and the boost area above it
function areas(g, s, W) {
    var d = s.data;
    if (d.has.smooth) area(g, s, W, d.yLine, d.ySmooth, s.smoothAlpha, null);
    if (d.has.space) area(g, s, W, d.ySmooth, d.yOut, s.spaceAlpha, VIOLET);
    if (d.has.boost) area(g, s, W, d.yBoost, d.yLine, s.boostAlpha, null);
}

// hueOutline(g, s, W, layout): the main outline in the frequency hues; the gradient is kept until the width changes
function hueOutline(g, s, W, layout) {
    if (!s.hueGrad) {
        s.hueGrad = g.pattern_create_linear(layout.xOfHz(layout.F_MIN, W), 0, layout.xOfHz(layout.F_MAX, W), 0);
        for (var i = 0; i < HUE_RGB.length; i++) {
            s.hueGrad.add_color_stop_rgba(i / (HUE_RGB.length - 1), HUE_RGB[i][0], HUE_RGB[i][1], HUE_RGB[i][2], 0.9);
        }
    }
    line(g, s.data, s.data.yLine);
    g.set_source(s.hueGrad);
    g.set_line_width(1.3);
    g.stroke();
}

// create(layout): spectrum drawing; column arrays are allocated once per width (each draw still allocates its gradient
// patterns)
function create(layout) {
    var s = createState(layout);

    // layers(...): y values of every column and the layers that exist in this view
    function layers(W, H, r, fft, sampleRate, mode, outGainDb) {
        s.prepare(W);
        var normal = mode === "normal", sc = normal && r.hasSidechain, anyWhite = false;
        var binHz = sampleRate / (2 * (r.smoothCutDb.length - 1));
        cutsToColumns(s, r, fft, binHz, W);
        if (normal) {
            fft.dispToColumns(r.referenceDb, binHz, s.ref, W, false);
            anyWhite = whiteAlpha(s, fft.main, W, layout);
        }
        s.smoothAlpha.fill(0); s.spaceAlpha.fill(0); s.boostAlpha.fill(0);
        if (normal) {
            normalColumns(s, fft, H, r.displayGainDb, sc, layout);
            curveColumns(s, H, layout);
        } else {
            outlineColumns(s, fft.main, H, r.displayGainDb, mode, outGainDb, layout);
            s.max.smooth = s.max.space = s.max.boost = s.max.duck = 0;
            s.max.curve = false;
        }
        markLayers(s, normal, sc, anyWhite);
        bandOpacity(s);
        return s.data;
    }

    // draw(g, W, H, ...): all layers of the view, bottom to top
    function draw(g, W, H, r, fft, sampleRate, mode, outGainDb, curveColor) {
        layers(W, H, r, fft, sampleRate, mode, outGainDb);
        var d = s.data;
        g.set_line_join("round");
        g.set_line_cap("round");
        if (d.has.sidechain) sidechain(g, d);
        if (d.has.duck) ducking(g, s, H, layout);
        areas(g, s, W);
        if (d.has.white) whiteLine(g, d, W);
        hueOutline(g, s, W, layout);
        if (d.has.smoothCurve) smoothCurve(g, s, curveColor);
        g.set_line_width(1);
    }

    // cutAt(x): total cut of column x in dB (negative = boost), 0 before the first layers()
    function cutAt(x) {
        var total = s.totalCutDb;
        return total ? total[Math.max(0, Math.min(total.length - 1, Math.round(x)))] : 0;
    }

    return { layers: layers, draw: draw, cutAt: cutAt };
}

if (typeof module !== "undefined") {
    module.exports = { create: create, viewMode: viewMode, outputDb: outputDb, deltaDb: deltaDb, sidechainY: sidechainY, reductionY: reductionY,
        duckY: duckY };
}
