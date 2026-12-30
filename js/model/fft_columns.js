/*
 fft_columns.js  --  turns FFT bin magnitudes of the display pfft~ into one level per pixel column

 WHAT   create(layout) returns a converter; update(magMain, magSc, sampleRate, W, dt) takes the two channels of the buffer
        ---viewfft (linear magnitude of bins 0..N/2-1: root of the mean power of left and right, FFT size N = 2 x array
        length; magSc may be null) and fills main and sc, one dB value per column x = 0..W-1 (frequency =
        layout.hzOfX(x, W)). It returns true only if a column changed
        visibly. dispToColumns(src, binHz, dst, W, strongest) maps a per-bin dB table of the engine onto the same columns,
        pairToColumns(a, b, binHz, dstA, dstB, W) two tables that are shown as their sum.
 LEVEL  The reference line and the cuts come from the engine's 2048-point FFT: detail level = [1 2 1] / 4 of the bin
        powers over 0.625 (2048 / 4)^2, a full-scale sine = 0 dB. The outline uses the same scale, so that a peak the
        engine cuts stands above the reference line and one it leaves alone stays below it. For Hann-windowed bins that
        level is the energy of the matching 8192-point bins, E = sum w P / (1.5 (N / 4)^2), P = magnitude squared:
          tone   the powers of its main lobe sum to 1.5 x (peak bin power), so E = the engine's peak level;
          noise  a window of total weight 9.6 bins (1 at offsets -4..4, 0.3 at -5 and 5) reads as the engine does,
                 although each 8192 bin alone is about 6 dB lower than a 2048 bin.
        Only the level comes from E, the detail stays at 8192 points: at every bin that is the largest of its window the
        correction E - P is taken, it is interpolated (dB) between those bins and added to all bins.
 COLUMNS a column at least one bin wide shows the largest bin inside it; a narrower one (lows) follows a monotone cubic
        through the neighbouring bins in dB (no steps, no overshoot). The column table is cached per W and sample rate.
        Engine tables: a wide column shows the value of largest size (strongest cut or boost) if `strongest`, else (a
        smooth curve) every column reads the monotone cubic at its centre.
        Table pairs: a wide column takes both values from the one bin with the largest |a + b|, so the shown sum is
        that of a real bin.
 TIME   one-pole in dB, rise 20 ms, fall 200 ms, independent of the frame rate (dt in seconds).
 BAD    a NaN / Inf bin counts as empty (power 0); a non-finite column restarts at the floor.
 WHY    No Max globals, so the maths is testable; no allocation per frame (30 fps, many instances).
*/

"use strict";

var FLOOR_DB = -120;
var EPS_DB = 0.05;              // smaller changes are not visible
var REACH = 5, EDGE_WEIGHT = 0.3;    // energy window: offsets -5..5, weight of the two outer bins
var RISE_S = 0.02, FALL_S = 0.2;

// create(layout): a new converter; layout = js/view/layout.js
function create(layout) {
    var lo = null, hi = null, pos = null;           // column table: bin range (lo > hi = interpolate at pos)
    var keyW = 0, keySr = 0, keyN = 0;
    var level = [null, null];                       // bin levels in dB on the engine's scale (main, sidechain)
    var power = null;                               // squared magnitudes of the channel being converted
    var binEdge = null, binAt = null, tableViewWidth = 0, tableBinHz = 0;    // column table of the engine tables
    var drawn = [null, null];                       // values of the last reported change
    var r = { main: new Float64Array(0), sc: new Float64Array(0) };

    // build(W, sr, n): column table and fresh column arrays
    function build(W, sr, n) {
        var df = sr / (2 * n), x;
        if (W !== keyW) {
            r.main = new Float64Array(W).fill(FLOOR_DB);
            r.sc = new Float64Array(W).fill(FLOOR_DB);
            drawn = [new Float64Array(W).fill(NaN), new Float64Array(W).fill(NaN)];
            lo = new Int32Array(W); hi = new Int32Array(W); pos = new Float64Array(W);
        }
        for (x = 0; x < W; x++) {
            var a = layout.hzOfX(x - 0.5, W) / df, b = layout.hzOfX(x + 0.5, W) / df;
            pos[x] = Math.min(n - 1, layout.hzOfX(x, W) / df);
            if (b - a >= 1) { lo[x] = Math.ceil(a); hi[x] = Math.min(n - 1, Math.ceil(b) - 1); }
            else { lo[x] = 1; hi[x] = 0; }
        }
        keyW = W; keySr = sr; keyN = n;
    }

    // toLevels(mag, out): bin magnitudes -> dB on the engine's scale (see LEVEL above)
    function toLevels(mag, out) {
        var n = mag.length, k, j, ref = 10 * Math.log(1.5 * n * n / 4) / Math.LN10;    // 1.5 (N / 4)^2, N = 2 n
        for (k = 0; k < n; k++) {
            var m = mag[k] * mag[k];
            power[k] = isFinite(m) ? m : 0;                 // a NaN / Inf bin counts as empty
        }
        var last = -1, lastCorr = 0;
        for (k = 0; k < n; k++) {
            var p = power[k], sum = p, top = p > 0;
            for (j = 1; j <= REACH && top; j++) {
                var w = j === REACH ? EDGE_WEIGHT : 1;
                var a = k - j >= 0 ? w * power[k - j] : 0, b = k + j < n ? w * power[k + j] : 0;
                if (a > p || b > p) top = false;
                sum += a + b;
            }
            if (!top) continue;
            var corr = 10 * Math.log(sum / p) / Math.LN10;
            if (last < 0) lastCorr = corr;
            for (j = last + 1; j <= k; j++) out[j] = lastCorr + (corr - lastCorr) * (j - last) / (k - last);
            last = k; lastCorr = corr;
        }
        for (k = last + 1; k < n; k++) out[k] = lastCorr;          // out[] holds the correction up to here
        for (k = 0; k < n; k++) out[k] = power[k] > 0 ? Math.max(FLOOR_DB, 10 * Math.log(power[k]) / Math.LN10 + out[k] - ref) : FLOOR_DB;
    }

    // clampedAt(v, k): v[k] with the index held inside the array
    function clampedAt(v, k) { return v[k < 0 ? 0 : (k >= v.length ? v.length - 1 : k)]; }

    // slope(d0, d1): tangent at a bin from the two neighbouring steps (harmonic mean, 0 at a turn = no overshoot)
    function slope(d0, d1) { return d0 * d1 > 0 ? 2 * d0 * d1 / (d0 + d1) : 0; }

    // cubicAt(v, p): monotone cubic through the table v at the fractional index p
    function cubicAt(v, p) {
        var k = Math.floor(p), t = p - k;
        var y0 = clampedAt(v, k - 1), y1 = clampedAt(v, k), y2 = clampedAt(v, k + 1), y3 = clampedAt(v, k + 2);
        var m1 = slope(y1 - y0, y2 - y1), m2 = slope(y2 - y1, y3 - y2), t2 = t * t, t3 = t2 * t;
        return y1 + (3 * t2 - 2 * t3) * (y2 - y1) + (t3 - 2 * t2 + t) * m1 + (t3 - t2) * m2;
    }

    // follow(mag, lvl, out, shown, up, down): move every column towards its new level; true = visibly changed
    function follow(mag, lvl, out, shown, up, down) {
        var changed = false, x, k;
        if (mag) toLevels(mag, lvl);
        for (x = 0; x < out.length; x++) {
            var v = FLOOR_DB;
            if (mag) {
                if (lo[x] > hi[x]) v = cubicAt(lvl, pos[x]);
                else for (k = lo[x]; k <= hi[x]; k++) v = Math.max(v, lvl[k]);
            }
            if (!isFinite(out[x])) out[x] = FLOOR_DB;       // the one-pole would keep it for ever
            out[x] += (v - out[x]) * (v > out[x] ? up : down);
            if (!(Math.abs(out[x] - shown[x]) <= EPS_DB)) changed = true;
        }
        if (changed) shown.set(out);
        return changed;
    }

    // update(magMain, magSc, sampleRate, W, dt): one frame; true = repaint needed
    r.update = function (magMain, magSc, sampleRate, W, dt) {
        if (!magMain || !magMain.length || !(sampleRate > 0) || !(W > 0)) return false;
        if (W !== keyW || sampleRate !== keySr || magMain.length !== keyN) build(W, sampleRate, magMain.length);
        if (!power || power.length !== magMain.length) {
            power = new Float64Array(magMain.length);
            level = [new Float64Array(magMain.length), new Float64Array(magMain.length)];
        }
        var up = 1 - Math.exp(-dt / RISE_S), down = 1 - Math.exp(-dt / FALL_S);
        var a = follow(magMain, level[0], r.main, drawn[0], up, down), b = follow(magSc, level[1], r.sc, drawn[1], up, down);
        return a || b;
    };

    // binTable(binHz, W): column edges and centres in bins of an engine table, rebuilt on a new W or bin step
    function binTable(binHz, W) {
        if (W === tableViewWidth && binHz === tableBinHz) return;
        var x;
        binEdge = new Float64Array(W + 1);
        binAt = new Float64Array(W);
        for (x = 0; x <= W; x++) binEdge[x] = layout.hzOfX(x - 0.5, W) / binHz;
        for (x = 0; x < W; x++) binAt[x] = layout.hzOfX(x, W) / binHz;
        tableViewWidth = W; tableBinHz = binHz;
    }

    // dispToColumns(src, binHz, dst, W, strongest): src[k] (dB) belongs to k x binHz -> columns
    r.dispToColumns = function (src, binHz, dst, W, strongest) {
        var n = src.length, x, k;
        binTable(binHz, W);
        for (x = 0; x < W; x++) {
            if (strongest && binEdge[x + 1] - binEdge[x] >= 1) {
                var v = 0, end = Math.min(n, Math.ceil(binEdge[x + 1]));
                for (k = Math.ceil(binEdge[x]); k < end; k++) if (Math.abs(src[k]) > Math.abs(v)) v = src[k];
                dst[x] = v;
            } else dst[x] = cubicAt(src, Math.min(n - 1, binAt[x]));
        }
    };

    // pairToColumns(a, b, binHz, dstA, dstB, W): two tables whose sum is shown -> two column arrays
    r.pairToColumns = function (a, b, binHz, dstA, dstB, W) {
        var n = a.length, x, k;
        binTable(binHz, W);
        for (x = 0; x < W; x++) {
            if (binEdge[x + 1] - binEdge[x] >= 1) {
                var va = 0, vb = 0, end = Math.min(n, Math.ceil(binEdge[x + 1]));
                for (k = Math.ceil(binEdge[x]); k < end; k++) {
                    if (Math.abs(a[k] + b[k]) > Math.abs(va + vb)) { va = a[k]; vb = b[k]; }
                }
                dstA[x] = va; dstB[x] = vb;
            } else {
                var p = Math.min(n - 1, binAt[x]);
                dstA[x] = cubicAt(a, p); dstB[x] = cubicAt(b, p);
            }
        }
    };

    return r;
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
