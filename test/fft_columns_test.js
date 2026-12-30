// fft_columns_test.js - js/model/fft_columns.js (FFT bin magnitudes of the display pfft~ -> one dB value per pixel column)
// What: magnitudes come from a real radix-2 FFT (unscaled) of Hann-windowed signals, N = 8192. The column level must be
//       on the scale of the engine's detail level (2048-point FFT, [1 2 1] / 4 of the bin powers over 0.625 x 512^2, a
//       full-scale sine = 0 dB), worked out here from those formulas: tones, two close tones, noise. Per-bin dB tables of
//       the engine (reference, cuts) onto columns. Time behaviour: one-pole in dB, rise 20 ms, fall 200 ms. A NaN or Inf
//       bin, or a non-finite column, never stays.
//       Column tables at other sample rates, after a change of rate, bin count or width, above Nyquist and without
//       a valid rate or width.
// Why:  the outline must stand above the reference line exactly where the engine cuts, and narrow cuts stay narrow.
// Run:  jsc test/fft_columns_test.js -- <project root>. Prints "FFT COLUMNS TEST OK".
var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
function load(p) { var m = { exports: {} }; (new Function("module", "exports", read(ROOT + p)))(m, m.exports); return m.exports; }
var layout = load("js/view/layout.js"), F = load("js/model/fft_columns.js");
var fails = [];
function eq(a, b, msg, tol) { if (!(Math.abs(a - b) <= (tol === undefined ? 1e-9 : tol))) fails.push(msg + ": " + a + " != " + b); }
function ok(c, msg) { if (!c) fails.push(msg); }

var N = 8192, BINS = N / 2, SR = 48000, DF = SR / N, W = 360, LONG = 100;
// mags(tones): |FFT| of the Hann-windowed sum of sines [[hz, amplitude], ...], first N / 2 bins
function mags(tones) {
    var x = new Float64Array(N);
    for (var i = 0; i < N; i++) for (var k = 0; k < tones.length; k++) x[i] += tones[k][1] * Math.sin(2 * Math.PI * tones[k][0] * i / SR);
    return spectrum(x, 0, N);
}
// spectrum(x, from, N): |FFT| of the Hann-windowed frame x[from .. from + N - 1], first N / 2 bins
function spectrum(x, from, N) {
    var re = new Float64Array(N), im = new Float64Array(N), i, j, k;
    for (i = 0; i < N; i++) re[i] = x[from + i] * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / N));
    for (i = 1, j = 0; i < N; i++) {
        for (var bit = N >> 1; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) { var t = re[i]; re[i] = re[j]; re[j] = t; }
    }
    for (var len = 2; len <= N; len <<= 1) {
        for (k = 0; k < len / 2; k++) {
            var wr = Math.cos(-2 * Math.PI * k / len), wi = Math.sin(-2 * Math.PI * k / len);
            for (i = k; i < N; i += len) {
                var h = i + len / 2, xr = re[h] * wr - im[h] * wi, xi = re[h] * wi + im[h] * wr;
                re[h] = re[i] - xr; im[h] = im[i] - xi; re[i] += xr; im[i] += xi;
            }
        }
    }
    var out = [];
    for (i = 0; i < N / 2; i++) out.push(Math.sqrt(re[i] * re[i] + im[i] * im[i]));
    return out;
}
var ZERO = []; for (var z = 0; z < BINS; z++) ZERO.push(0);
function steady(main, sc, w) { var c = F.create(layout); c.update(main, sc, SR, w || W, LONG); return c; }
function peakColumn(a) { var p = 0; for (var x = 1; x < a.length; x++) if (a[x] > a[p]) p = x; return p; }
function colOf(hz) { return Math.round(layout.xOfHz(hz, W)); }
var db = function (amp) { return 20 * Math.log10(amp); };
// engineDb(m, k): the engine's detail level of bin k of a 2048-point magnitude spectrum
function engineDb(m, k) { return 10 * Math.log10((0.25 * m[k - 1] * m[k - 1] + 0.5 * m[k] * m[k] + 0.25 * m[k + 1] * m[k + 1]) / (0.625 * 512 * 512)); }

// sine at a bin centre: level and column
var f = 171 * DF, c = steady(mags([[f, 0.5]]), ZERO);
ok(c.main.length === W && c.sc.length === W, "one value per column");
eq(peakColumn(c.main), colOf(f), "bin centre: column");
eq(c.main[colOf(f)], db(0.5), "bin centre: level", 0.01);
ok(c.sc.every(function (v) { return v === -120; }), "silent sidechain sits on the floor");
// the sidechain input is the second array, same scale
c = steady(ZERO, mags([[f, 0.25]]));
eq(c.sc[colOf(f)], db(0.25), "sidechain level", 0.01);
ok(c.main.every(function (v) { return v === -120; }), "silent main");
// the same tone through the engine's formula: both agree
var x8 = new Float64Array(N); for (var n = 0; n < N; n++) x8[n] = 0.5 * Math.sin(2 * Math.PI * 171 * DF * n / SR);
var m2 = spectrum(x8, 0, 2048), k2 = Math.round(171 * DF / (SR / 2048));
ok(Math.abs(engineDb(m2, k2) - db(0.5)) < 1.5, "engine formula sanity");
f = 42 * SR / 2048; c = steady(mags([[f, 0.5]]), ZERO);
for (n = 0; n < N; n++) x8[n] = 0.5 * Math.sin(2 * Math.PI * f * n / SR);
eq(c.main[peakColumn(c.main)], engineDb(spectrum(x8, 0, 2048), 42), "tone: outline = engine level", 0.02);
// half way between two bins of the 8192 FFT: the energy is the same, so is the level (no scalloping)
f = 171.5 * DF; c = steady(mags([[f, 0.5]]), ZERO);
eq(c.main[peakColumn(c.main)], db(0.5), "between bins: level", 0.05);
ok(Math.abs(peakColumn(c.main) - layout.xOfHz(f, W)) <= 1, "between bins: column");
// two tones 10 bins apart at 1 kHz stay two peaks, each at its own level
var f2 = 181 * DF;
c = steady(mags([[171 * DF, 0.4], [f2, 0.2]]), ZERO);
var a = colOf(171 * DF), b = colOf(f2), dip = 0;
for (var x = a; x <= b; x++) dip = Math.min(dip, c.main[x]);
ok(b - a >= 2, "columns apart");
eq(c.main[a], db(0.4), "close tones: first level", 0.1); eq(c.main[b], db(0.2), "close tones: second level", 0.1);
ok(c.main[a] - dip > 10 && c.main[b] - dip > 10, "dip between the peaks: " + c.main[a] + " " + dip + " " + c.main[b]);
// equal magnitudes m in every bin: the window of 9.6 bins over 1.5 x 2048^2
var flat = []; for (var k = 0; k < BINS; k++) flat.push(3);
c = steady(flat, ZERO);
eq(c.main[colOf(1000)], 10 * Math.log10(9.6 * 9 / (1.5 * 2048 * 2048)), "flat spectrum", 1e-6);
// noise: the outline sits on the engine level of the same noise (mean power of 2048 frames), within 0.5 dB, not 6 dB low
var noise = new Float64Array(N * 8), seed = 12345;
for (n = 0; n < noise.length; n++) { seed = (seed * 16807) % 2147483647; noise[n] = 0.6 * (seed / 2147483647 - 0.5); }
var pw = 0, cnt = 0;
for (var at = 0; at + 2048 <= noise.length; at += 1024) {
    var mm = spectrum(noise, at, 2048);
    for (k = 40; k < 900; k++) { pw += Math.pow(10, engineDb(mm, k) / 10); cnt++; }
}
var eng = 10 * Math.log10(pw / cnt), sum = 0, num = 0;
for (at = 0; at + N <= noise.length; at += N) {
    c = steady(spectrum(noise, at, N), ZERO);
    for (x = colOf(1000); x <= colOf(18000); x++) { sum += c.main[x]; num++; }
}
eq(sum / num, eng, "noise: outline level vs engine level", 0.5);
// lows: less than one bin per column -> monotone, strictly changing between two neighbouring bins (no stairs)
var ramp = [], level = function (k) { return k <= 20 ? -60 : -30; };
var magFor = function (d) { return Math.sqrt(1.5 * 2048 * 2048 / 9.6) * Math.pow(10, d / 20); };     // flat level d
for (k = 0; k < BINS; k++) ramp.push(magFor(level(k)));
var w2 = 2000; c = steady(ramp, ZERO, w2);
var first = Math.ceil(layout.xOfHz(20 * DF, w2)), last = Math.floor(layout.xOfHz(21 * DF, w2));
ok(last - first > 10, "many columns between two low bins");
for (x = first + 1; x <= last; x++) ok(c.main[x] > c.main[x - 1], "monotone, no plateau at column " + x);
for (x = Math.ceil(layout.xOfHz(8 * DF, w2)); x < Math.floor(layout.xOfHz(14 * DF, w2)); x++) eq(c.main[x], -60, "flat bins stay flat", 1e-6);
// several bins per column: the maximum wins, not the mean or the centre
var spike = ZERO.slice(); spike[1707] = N / 4;                     // amplitude 1 at about 10 kHz (20 bins per column here)
c = steady(spike, ZERO);
eq(c.main[peakColumn(c.main)], 10 * Math.log10(2048 * 2048 / (1.5 * 2048 * 2048)), "single bin survives the reduction", 1e-6);
// rise 20 ms, fall 200 ms
f = 171 * DF; var tone = mags([[f, 0.5]]), T = db(0.5), X = colOf(f);
var t = F.create(layout); t.update(tone, ZERO, SR, W, 0.02);
eq(t.main[X], -120 + (T + 120) * (1 - Math.exp(-1)), "rise", 0.01);
t = steady(tone, ZERO); t.update(ZERO, ZERO, SR, W, 0.2);
eq(t.main[X], -120 + (T + 120) * Math.exp(-1), "fall", 0.01);
// frame-rate independence
var t1 = F.create(layout), t2 = F.create(layout);
t1.update(tone, ZERO, SR, W, 0.03);
for (var i = 0; i < 3; i++) t2.update(tone, ZERO, SR, W, 0.01);
eq(t2.main[X], t1.main[X], "dt independent rise", 1e-9);
t1 = steady(tone, ZERO); t2 = steady(tone, ZERO);
t1.update(ZERO, ZERO, SR, W, 0.3);
for (i = 0; i < 10; i++) t2.update(ZERO, ZERO, SR, W, 0.03);
eq(t2.main[X], t1.main[X], "dt independent fall", 1e-9);
// change flag and array reuse
var u = F.create(layout);
ok(u.update(tone, ZERO, SR, W, LONG) === true, "first update changes");
var keep = u.main;
ok(u.update(tone, ZERO, SR, W, LONG) === false, "same input: no change");
ok(u.update(ZERO, ZERO, SR, W, 0.033) === true, "falling: change");
ok(u.main === keep, "no new column array per frame");
ok(u.update(ZERO, ZERO, SR, 400, 0.033) === true && u.main.length === 400, "new width");
u.update(ZERO, ZERO, SR, 400, LONG);
ok(u.update(ZERO, ZERO, SR, 400, 0.033) === false, "silence: no change");
ok(u.update(ZERO, null, SR, 400, 0.033) === false, "no sidechain array = silence");
// another sample rate rebuilds the bin table
u = F.create(layout); u.update(tone, ZERO, SR, W, LONG); u.update(tone, ZERO, 96000, W, LONG);
eq(peakColumn(u.main), colOf(171 * 96000 / N), "96 kHz: bin 171 is one octave up");
// engine tables (bin k at k x binHz): a wide column shows its strongest cut (or boost), a narrow one interpolates
var table = new Float64Array(1025), out = new Float64Array(W), BHZ = 48000 / 2048;
table[427] = 7; c = F.create(layout); c.dispToColumns(table, BHZ, out, W, true);
var col = colOf(427 * BHZ);
eq(out[col], 7, "strongest bin of a wide column"); eq(out[col - 3], 0, "nothing beside"); eq(out[col + 3], 0, "nothing beside");
table[427] = -5; table[428] = 2; c.dispToColumns(table, BHZ, out, W, true); eq(out[col], -5, "a boost counts by its size");
table.fill(0); table[3] = 4; table[4] = 4; table[5] = 8; c.dispToColumns(table, BHZ, out, W, true);
var lo3 = Math.ceil(layout.xOfHz(3 * BHZ, W)), hi5 = Math.floor(layout.xOfHz(5 * BHZ, W));
ok(hi5 - lo3 > 10, "low bins span many columns");
for (x = lo3 + 1; x <= hi5; x++) ok(out[x] >= out[x - 1] - 1e-9 && out[x] - out[x - 1] < 1.5, "smooth, no stair step at " + x + ": " + out[x - 1] + " " + out[x]);
for (x = lo3; x <= hi5; x++) ok(out[x] >= 4 - 1e-9 && out[x] <= 8 + 1e-9, "no overshoot at " + x);
// a smooth curve (the reference) is read at the column centre, not as the extreme of the column
for (k = 0; k < 1025; k++) table[k] = -k / 10;
c.dispToColumns(table, BHZ, out, W, false);
eq(out[col], -layout.hzOfX(col, W) / BHZ / 10, "reference at the column centre", 1e-6);
eq(out[0], -layout.hzOfX(0, W) / BHZ / 10, "below the first bin step", 0.1);
// two tables whose sum is shown: a wide column takes both parts from the one bin with the largest |a + b|
var ta = new Float64Array(1025), tb = new Float64Array(1025), oa = new Float64Array(W), ob = new Float64Array(W);
ok(Math.floor(layout.xOfHz(428 * BHZ, W) + 0.5) === col, "bins 427 and 428 share a column");
ta[427] = 12; ta[428] = 3; tb[428] = 8;
c.pairToColumns(ta, tb, BHZ, oa, ob, W);
eq(oa[col], 12, "pair: first part of the winning bin"); eq(ob[col], 0, "pair: second part of the same bin");
eq(oa[col - 3], 0, "pair: nothing beside"); eq(ob[col + 3], 0, "pair: nothing beside");
tb[428] = 10; c.pairToColumns(ta, tb, BHZ, oa, ob, W);
eq(oa[col], 3, "pair: the larger sum wins, first part"); eq(ob[col], 10, "pair: the larger sum wins, second part");
ta.fill(0); tb.fill(0); ta[427] = -9; tb[427] = 1; ta[428] = 4; tb[428] = 2;
c.pairToColumns(ta, tb, BHZ, oa, ob, W);
eq(oa[col], -9, "pair: a boost counts by its size"); eq(ob[col], 1, "pair: with its second part");
// narrow columns interpolate each table as dispToColumns does; another width and bin step rebuild the shared table
ta.fill(0); tb.fill(0); ta[3] = 4; ta[4] = 4; ta[5] = 8; tb[3] = 6; tb[4] = 1;
var wa = new Float64Array(W), wb = new Float64Array(W), lows = 0;
c.pairToColumns(ta, tb, BHZ, oa, ob, W);
F.create(layout).dispToColumns(ta, BHZ, wa, W, true); F.create(layout).dispToColumns(tb, BHZ, wb, W, true);
for (x = lo3; x <= hi5; x++) { if (Math.abs(oa[x] - wa[x]) > 1e-9 || Math.abs(ob[x] - wb[x]) > 1e-9) lows++; }
ok(lows === 0, "pair: narrow columns as dispToColumns, wrong: " + lows);
var pa = new Float64Array(200), pb = new Float64Array(200), BHZ2 = 96000 / 2048, col2 = Math.round(layout.xOfHz(427 * BHZ2, 200));
ta.fill(0); tb.fill(0); ta[427] = 5; tb[427] = 2;
c.pairToColumns(ta, tb, BHZ2, pa, pb, 200);
eq(pa[col2], 5, "pair: new width and bin step"); eq(pb[col2], 2, "pair: new width and bin step");
// a NaN / Inf bin in one frame: every column stays finite, only the columns at the bin move, then all settle again
function finite(a) { return Array.prototype.every.call(a, function (v) { return isFinite(v); }); }
function same(a, want, msg) {
    for (var x = 0; x < want.length; x++) if (!(Math.abs(a[x] - want[x]) <= 0.05)) { fails.push(msg + ", column " + x + ": " + a[x] + " != " + want[x]); return; }
}
var BAD = 1000, xBad = colOf(BAD * DF);
[NaN, Infinity].forEach(function (bad) {
    ["main", "sc"].forEach(function (ch) {
        var name = bad + " in " + ch, dirty = flat.slice(); dirty[BAD] = bad;
        var u = steady(flat, flat), want = Array.prototype.slice.call(u[ch]);
        u.update(ch === "main" ? dirty : flat, ch === "sc" ? dirty : flat, SR, W, 0.033);
        ok(finite(u.main) && finite(u.sc), name + ": finite in the bad frame");
        for (var x = 0; x < W; x++) if (Math.abs(x - xBad) > 1 && !(Math.abs(u[ch][x] - want[x]) <= 1e-6)) { fails.push(name + ": column " + x + " away from the bin moved: " + u[ch][x]); break; }
        var allFinite = true;
        for (var i = 0; i < 100; i++) { u.update(flat, flat, SR, W, 0.033); allFinite = allFinite && finite(u.main) && finite(u.sc); }
        ok(allFinite, name + ": finite in the clean frames");
        same(u[ch], want, name + ": back to the settled values");
        ok(u.update(flat, flat, SR, W, 0.033) === false, name + ": no endless repaint");
    });
});
// a column that is non-finite anyway is reset before the next step
[NaN, Infinity, -Infinity].forEach(function (bad) {
    var u = steady(flat, flat), want = Array.prototype.slice.call(u.main);
    u.main[5] = bad; u.sc[colOf(1000)] = bad;
    u.update(flat, flat, SR, W, 0.033);
    ok(finite(u.main) && finite(u.sc), bad + " column: finite after one frame");
    for (var i = 0; i < 100; i++) u.update(flat, flat, SR, W, 0.033);
    same(u.main, want, bad + " column: main recovers"); same(u.sc, want, bad + " column: sc recovers");
    ok(u.update(flat, flat, SR, W, 0.033) === false, bad + " column: no endless repaint");
});
// spikeAt(n, hz, sr): n magnitudes, one full bin at the bin nearest to hz (bin k = k x sr / (2 n))
function spikeAt(n, hz, sr) { var a = new Array(n).fill(0); a[Math.round(hz * 2 * n / sr)] = n / 2; return a; }
// isAt(cols, hz, w, msg): the highest column is within one pixel of the x of hz
function isAt(cols, hz, w, msg) { var p = peakColumn(cols); ok(Math.abs(p - layout.xOfHz(hz, w)) <= 1, msg + ": column " + p + " != " + layout.xOfHz(hz, w)); }
// tableAt(sr, hz): per-bin dB table of the engine (bin k = k x sr / 2048) with a bell a third of an octave wide at hz
function tableAt(sr, hz) {
    var t = new Float64Array(1025);
    for (var k = 1; k < 1025; k++) { var o = Math.log2(k * sr / 2048 / hz) / 0.15; t[k] = 9 * Math.exp(-0.5 * o * o); }
    return t;
}
// one converter through several rates at one width: spectrum and engine tables follow each
var sw = F.create(layout), so = new Float64Array(W), s2 = new Float64Array(W), s3 = new Float64Array(W);
[48000, 44100, 96000, 48000].forEach(function (sr) {
    var sp = spikeAt(BINS, 3000, sr);
    sw.update(sp, sp, sr, W, LONG);
    isAt(sw.main, 3000, W, sr + " Hz: main"); isAt(sw.sc, 3000, W, sr + " Hz: sidechain");
    var tab = tableAt(sr, 3000);
    sw.dispToColumns(tab, sr / 2048, so, W, true); isAt(so, 3000, W, sr + " Hz: cut table");
    sw.dispToColumns(tab, sr / 2048, so, W, false); isAt(so, 3000, W, sr + " Hz: reference table");
    sw.pairToColumns(tab, new Float64Array(1025), sr / 2048, s2, s3, W); isAt(s2, 3000, W, sr + " Hz: table pair");
});
// another bin count, then another width, on the same converter
var bc = F.create(layout);
[[4096, 360], [2048, 360], [8192, 360], [8192, 500], [4096, 250]].forEach(function (t) {
    var sp = spikeAt(t[0], 3000, SR), msg = t[0] + " bins, width " + t[1];
    bc.update(sp, sp, SR, t[1], LONG);
    ok(bc.main.length === t[1] && bc.sc.length === t[1], msg + ": one value per column");
    isAt(bc.main, 3000, t[1], msg + ": main"); isAt(bc.sc, 3000, t[1], msg + ": sidechain");
    var co = new Float64Array(t[1]); bc.dispToColumns(tableAt(SR, 3000), SR / 2048, co, t[1], true); isAt(co, 3000, t[1], msg + ": cut table");
});
// no valid sample rate or width: nothing happens, the last columns stay
var gu = steady(mags([[171 * DF, 0.5]]), ZERO), was = Array.prototype.slice.call(gu.main), arr = gu.main;
[[0, W], [-48000, W], [NaN, W], [undefined, W], [SR, 0], [SR, -5], [SR, NaN], [SR, undefined]].forEach(function (t) {
    ok(gu.update(ZERO, ZERO, t[0], t[1], LONG) === false, "rate " + t[0] + ", width " + t[1] + ": no change reported");
    ok(gu.main === arr && was.every(function (v, i) { return arr[i] === v; }), "rate " + t[0] + ", width " + t[1] + ": columns kept");
});
ok(F.create(layout).update(null, null, SR, W, LONG) === false && F.create(layout).update([], null, SR, W, LONG) === false, "no magnitudes: no change");
// 32 kHz: the display reaches 20 kHz, the bins end at 16 kHz (engine tables) / just below (spectrum)
var top = new Array(BINS).fill(0); top[BINS - 1] = BINS / 2;
var TOPDB = 10 * Math.log10(2048 * 2048 / (1.5 * 2048 * 2048));      // one bin of magnitude N / 4
[360, 4000].forEach(function (w) {
    var u = F.create(layout); u.update(top, null, 32000, w, LONG);
    var first = Math.ceil(layout.xOfHz(16000, w)) + 1, bad = 0, x;
    for (x = first; x < w; x++) if (!(Math.abs(u.main[x] - TOPDB) <= 1e-6)) bad++;
    ok(bad === 0, "32 kHz, width " + w + ": columns above Nyquist not at the last bin: " + bad);
    // engine table: a column with no bin in it shows no cut (strongest), a curve stays at its last value
    var tab = new Float64Array(1025).fill(6), out = new Float64Array(w);
    [[true, 0], [false, 6]].forEach(function (t) {
        u.dispToColumns(tab, 32000 / 2048, out, w, t[0]);
        var wrong = 0;
        for (x = first; x < w; x++) if (!(Math.abs(out[x] - t[1]) <= 1e-6)) wrong++;
        ok(wrong === 0, "32 kHz table, width " + w + ", strongest " + t[0] + ": columns above Nyquist wrong: " + wrong);
    });
});
if (fails.length) { print("FFT COLUMNS TEST FAILED:\n" + fails.slice(0, 25).join("\n")); quit(1); }
print("FFT COLUMNS TEST OK");
