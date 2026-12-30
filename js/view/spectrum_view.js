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

// create(layout): spectrum drawing; column arrays are allocated once per width (each draw still allocates its gradient
// patterns)
function create(layout) {
    var B = layout.ALPHA_STOPS;
    var bandX = new Float64Array(B), bandHue = [], cacheW = -1, hueGrad = null;
    var band = null, smoothCutDb = null, spaceRestDb = null, duckDb = null, totalCutDb = null, ref = null, near = null, refAlpha = null;
    var smoothAlpha = new Float64Array(B), spaceAlpha = new Float64Array(B), boostAlpha = new Float64Array(B);
    var layerData = {
        x0: 0, x1: 0, refAlpha: null, yLine: null, ySmooth: null, yOut: null, yBoost: null, yWhite: null, ySc: null, yDuck: null,
        yCutBase: null, yCutEdge: null,
        has: { smooth: false, space: false, boost: false, white: false, sidechain: false, duck: false, smoothCurve: false }
    };
    var scBuf = null, white = null, duckBuf = null;
    var baseBuf = null, edgeBuf = null, duckSeen = null, curveSeen = null;    // Seen: 1 = column gets an outline

    // prepare(W): column arrays and band positions for this width
    function prepare(W) {
        if (W === cacheW) return;
        cacheW = W;
        hueGrad = null;
        band = new Int32Array(W);
        smoothCutDb = new Float64Array(W); spaceRestDb = new Float64Array(W); duckDb = new Float64Array(W); totalCutDb = new Float64Array(W);
        ref = new Float64Array(W); near = new Float64Array(W); refAlpha = new Float64Array(W);
        layerData.refAlpha = refAlpha;
        layerData.yLine = new Float64Array(W); layerData.ySmooth = new Float64Array(W); layerData.yOut = new Float64Array(W);
        layerData.yBoost = new Float64Array(W); white = new Float64Array(W); scBuf = new Float64Array(W);
        duckBuf = new Float64Array(W);
        baseBuf = new Float64Array(W); edgeBuf = new Float64Array(W);
        duckSeen = new Uint8Array(W); curveSeen = new Uint8Array(W);
        layerData.x0 = layout.PAD; layerData.x1 = W - layout.PAD;
        for (var x = 0; x < W; x++) band[x] = layout.stopAtX(x, W);
        for (var i = 0; i < B; i++) {
            bandX[i] = layout.xOfHz(layout.stopHz(i), W);
            bandHue[i] = hueAt(Math.log(layout.stopHz(i) / layout.F_MIN) / Math.log(layout.F_MAX / layout.F_MIN));
        }
    }

    // whiteAlpha(main, W): opacity 0..1 of the reference line per column, from the reference in ref[]; true = any visible
    function whiteAlpha(main, W) {
        var x, k, any = false, top = FLOOR_DB, step = 1 / WHITE_TAPER;
        var half = Math.max(1, Math.round(WHITE_NEAR_OCT * (layerData.x1 - layerData.x0) * Math.LN2 / Math.log(layout.F_MAX / layout.F_MIN)));
        for (x = layerData.x0; x <= layerData.x1; x++) if (main[x] > top) top = main[x];
        for (x = layerData.x0; x <= layerData.x1; x++) {
            var n = FLOOR_DB, end = Math.min(layerData.x1, x + half);
            for (k = Math.max(layerData.x0, x - half); k <= end; k++) if (main[k] > n) n = main[k];
            near[x] = n;
            refAlpha[x] = (n > SIGNAL_DB && ref[x] > ENGINE_FLOOR_DB) ?
                Math.max(0, Math.min(1, (Math.min(n, ref[x]) - top + WHITE_RANGE_DB) / WHITE_FADE_DB)) : 0;
        }
        for (x = layerData.x0 + 1; x <= layerData.x1; x++) if (refAlpha[x] > refAlpha[x - 1] + step) refAlpha[x] = refAlpha[x - 1] + step;
        for (x = layerData.x1 - 1; x >= layerData.x0; x--) if (refAlpha[x] > refAlpha[x + 1] + step) refAlpha[x] = refAlpha[x + 1] + step;
        for (x = layerData.x0; x <= layerData.x1; x++) if (refAlpha[x] > 0) any = true;
        return any;
    }

    // layers(...): y values of every column and the layers that exist in this view
    function layers(W, H, r, fft, sampleRate, mode, outGainDb) {
        prepare(W);
        var normal = mode === "normal", sc = normal && r.hasSidechain, x, b, yMax = H + 4;
        var maxSm = 0, maxSp = 0, maxBo = 0, maxDuck = 0, anyWhite = false, anyCurve = false;
        var binHz = sampleRate / (2 * (r.smoothCutDb.length - 1));
        fft.pairToColumns(r.smoothCutDb, r.spaceRestDb, binHz, smoothCutDb, spaceRestDb, W);       // one bin per column: the sum is a real cut
        fft.dispToColumns(r.duck, binHz, duckDb, W, true);
        for (x = 0; x < W; x++) totalCutDb[x] = smoothCutDb[x] + spaceRestDb[x];
        if (normal) {
            fft.dispToColumns(r.referenceDb, binHz, ref, W, false);
            anyWhite = whiteAlpha(fft.main, W);
        }
        smoothAlpha.fill(0); spaceAlpha.fill(0); boostAlpha.fill(0);

        // yOf(db): level axis, held just below the display
        function yOf(db) { return Math.min(yMax, layout.yOfDb(db, H, r.displayGainDb)); }

        for (x = layerData.x0; x <= layerData.x1; x++) {
            var input = fft.main[x];
            if (!normal) {
                layerData.yLine[x] = yOf(mode === "output" ? outputDb(input, totalCutDb[x], outGainDb) : deltaDb(input, totalCutDb[x], outGainDb));
                continue;
            }
            var cut = Math.max(totalCutDb[x], 0), boost = Math.max(-totalCutDb[x], 0);
            var smooth = Math.min(cut, Math.max(smoothCutDb[x], 0)), space = cut - smooth;
            layerData.yLine[x] = yOf(input);
            layerData.ySmooth[x] = yOf(input - smooth);
            layerData.yOut[x] = yOf(input - cut);
            layerData.yBoost[x] = yOf(input + boost);
            white[x] = yOf(ref[x]);
            duckBuf[x] = duckY(duckDb[x], H, layout);
            if (duckDb[x] > maxDuck) maxDuck = duckDb[x];
            duckSeen[x] = duckDb[x] >= SEEN_DB ? 1 : 0;
            var total = totalCutDb[x], base = total >= 0 ? Math.max(0, duckDb[x]) : 0;
            var edge = total >= 0 ? Math.max(base, total) : total;
            baseBuf[x] = reductionY(base, H, layout);
            edgeBuf[x] = reductionY(edge, H, layout);
            curveSeen[x] = Math.abs(edge - base) >= SEEN_DB ? 1 : 0;
            if (curveSeen[x]) anyCurve = true;
            b = band[x];
            if (smooth > smoothAlpha[b]) smoothAlpha[b] = smooth;
            if (space > spaceAlpha[b]) spaceAlpha[b] = space;
            if (boost > boostAlpha[b]) boostAlpha[b] = boost;
            if (smooth > maxSm) maxSm = smooth;
            if (space > maxSp) maxSp = space;
            if (boost > maxBo) maxBo = boost;
            if (sc) scBuf[x] = sidechainY(fft.sc[x], H);
        }
        layerData.yWhite = normal ? white : null;
        layerData.ySc = sc ? scBuf : null;
        layerData.has.smooth = maxSm >= SEEN_DB;
        layerData.has.space = maxSp >= SEEN_DB;
        layerData.has.boost = maxBo >= SEEN_DB;
        layerData.has.white = anyWhite;
        layerData.has.sidechain = sc;
        layerData.has.duck = maxDuck >= SEEN_DB;
        layerData.yDuck = layerData.has.duck ? duckBuf : null;
        layerData.has.smoothCurve = normal && anyCurve;
        layerData.yCutBase = layerData.has.smoothCurve ? baseBuf : null;
        layerData.yCutEdge = layerData.has.smoothCurve ? edgeBuf : null;
        for (b = 0; b < B; b++) {                    // depth per band -> opacity per gradient stop
            smoothAlpha[b] = cutAlpha(smoothAlpha[b]);
            spaceAlpha[b] = cutAlpha(spaceAlpha[b]);
            boostAlpha[b] = 0.5 * cutAlpha(boostAlpha[b]);
        }
        return layerData;
    }

    // line(g, ys): polyline through the columns
    function line(g, ys) {
        g.move_to(layerData.x0, ys[layerData.x0]);
        for (var x = layerData.x0 + 1; x <= layerData.x1; x++) g.line_to(x, ys[x]);
    }

    // area(g, W, top, bottom, al, rgb): area between two column curves, one gradient with alpha per band;
    // rgb = fixed colour, null = the band hue
    function area(g, W, top, bottom, al, rgb) {
        var p = g.pattern_create_linear(0, 0, W, 0), c = rgb || bandHue[0], i, x;
        p.add_color_stop_rgba(0, c[0], c[1], c[2], al[0]);
        for (i = 0; i < B; i++) {
            c = rgb || bandHue[i];
            p.add_color_stop_rgba(bandX[i] / W, c[0], c[1], c[2], al[i]);
        }
        p.add_color_stop_rgba(1, c[0], c[1], c[2], al[B - 1]);
        line(g, top);
        for (x = layerData.x1; x >= layerData.x0; x--) g.line_to(x, bottom[x]);
        g.close_path();
        g.set_source(p);
        g.fill();
    }

    // whiteLine(g, W): the reference line; columns without signal are left out, the fade sits in the stroke paint
    function whiteLine(g, W) {
        var ys = layerData.yWhite, x, on = false, solid = true;
        for (x = layerData.x0; x <= layerData.x1; x++) if (refAlpha[x] < 1) { solid = false; break; }
        if (solid) {
            line(g, ys);
            g.set_source_rgba(1, 1, 1, 0.4);
        } else {
            var grad = g.pattern_create_linear(0, 0, W, 0);
            for (x = layerData.x0; x <= layerData.x1; x++) {
                if (x === layerData.x0 || x === layerData.x1 || refAlpha[x] !== refAlpha[x - 1] || refAlpha[x] !== refAlpha[x + 1]) grad.add_color_stop_rgba(x / W, 1, 1, 1, 0.4 * refAlpha[x]);
                if (refAlpha[x] > 0 || (x > layerData.x0 && refAlpha[x - 1] > 0) || (x < layerData.x1 && refAlpha[x + 1] > 0)) {
                    if (on) g.line_to(x, ys[x]); else g.move_to(x, ys[x]);
                    on = true;
                } else on = false;
            }
            g.set_source(grad);
        }
        g.set_line_width(1);
        g.stroke();
    }

    // sidechain(g): light violet fill from the top edge and an outline where there is signal
    function sidechain(g) {
        var ys = layerData.ySc, x, on = false;
        g.move_to(layerData.x0, 0);
        for (x = layerData.x0; x <= layerData.x1; x++) g.line_to(x, ys[x]);
        g.line_to(layerData.x1, 0);
        g.close_path();
        g.set_source_rgba(VIOLET[0], VIOLET[1], VIOLET[2], 0.10);
        g.fill();
        for (x = layerData.x0; x <= layerData.x1; x++) {
            if (ys[x] > 0) {
                if (on) g.line_to(x, ys[x]); else g.move_to(x, ys[x]);
                on = true;
            } else on = false;
        }
        g.set_source_rgba(VIOLET[0], VIOLET[1], VIOLET[2], 0.45);
        g.set_line_width(1);
        g.stroke();
    }

    // outline(g, ys, seen, c): 1.5 px polyline in colour c through the columns marked in seen[], broken in between
    function outline(g, ys, seen, c) {
        var x, on = false;
        for (x = layerData.x0; x <= layerData.x1; x++) {
            if (seen[x]) {
                if (on) g.line_to(x, ys[x]); else g.move_to(x, ys[x]);
                on = true;
            } else on = false;
        }
        g.set_source_rgba(c[0], c[1], c[2], 0.95);
        g.set_line_width(1.5);
        g.stroke();
    }

    // ducking(g, H): violet area from the centre line down to the curve, outline only where something is reduced
    function ducking(g, H) {
        var ys = layerData.yDuck, y0 = duckY(0, H, layout), x;
        g.move_to(layerData.x0, y0);
        for (x = layerData.x0; x <= layerData.x1; x++) g.line_to(x, ys[x]);
        g.line_to(layerData.x1, y0);
        g.close_path();
        g.set_source_rgba(VIOLET[0], VIOLET[1], VIOLET[2], 0.35);
        g.fill();
        outline(g, ys, duckSeen, VIOLET);
    }

    // smoothCurve(g, c): area of the Smooth cut / boost between its two edges in colour c, outline where they differ
    function smoothCurve(g, c) {
        var base = layerData.yCutBase, edge = layerData.yCutEdge, x;
        line(g, base);
        for (x = layerData.x1; x >= layerData.x0; x--) g.line_to(x, edge[x]);
        g.close_path();
        g.set_source_rgba(c[0], c[1], c[2], 0.35);
        g.fill();
        outline(g, edge, curveSeen, c);
    }

    // draw(g, W, H, ...): all layers of the view
    function draw(g, W, H, r, fft, sampleRate, mode, outGainDb, curveColor) {
        layers(W, H, r, fft, sampleRate, mode, outGainDb);
        g.set_line_join("round");
        g.set_line_cap("round");
        if (layerData.has.sidechain) sidechain(g);
        if (layerData.has.duck) ducking(g, H);
        if (layerData.has.smooth) area(g, W, layerData.yLine, layerData.ySmooth, smoothAlpha, null);
        if (layerData.has.space) area(g, W, layerData.ySmooth, layerData.yOut, spaceAlpha, VIOLET);
        if (layerData.has.boost) area(g, W, layerData.yBoost, layerData.yLine, boostAlpha, null);
        if (layerData.has.white) whiteLine(g, W);
        if (!hueGrad) {
            hueGrad = g.pattern_create_linear(layout.xOfHz(layout.F_MIN, W), 0, layout.xOfHz(layout.F_MAX, W), 0);
            for (var i = 0; i < HUE_RGB.length; i++) {
                hueGrad.add_color_stop_rgba(i / (HUE_RGB.length - 1), HUE_RGB[i][0], HUE_RGB[i][1], HUE_RGB[i][2], 0.9);
            }
        }
        line(g, layerData.yLine);
        g.set_source(hueGrad);
        g.set_line_width(1.3);
        g.stroke();
        if (layerData.has.smoothCurve) smoothCurve(g, curveColor);
        g.set_line_width(1);
    }

    // cutAt(x): total cut of column x in dB (negative = boost), 0 before the first layers()
    function cutAt(x) { return totalCutDb ? totalCutDb[Math.max(0, Math.min(totalCutDb.length - 1, Math.round(x)))] : 0; }

    return { layers: layers, draw: draw, cutAt: cutAt };
}

if (typeof module !== "undefined") {
    module.exports = { create: create, viewMode: viewMode, outputDb: outputDb, deltaDb: deltaDb, sidechainY: sidechainY, reductionY: reductionY,
        duckY: duckY };
}
