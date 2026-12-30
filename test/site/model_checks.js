/*
 model_checks.js  --  measurements on the demo page's model and signal loops for test/site/test_model.py

 USAGE  jsc model_checks.js -- <info.js> <engine.js> <project root> <check> [json]; prints one JSON object.
*/
"use strict";
var window = this;
var files = arguments;
load(files[0]);
load(files[1]);
load(files[2] + "/site/signals.js");
load(files[2] + "/site/model.js");

var SR = 48000, LEN = 192000;
var check = files[3], arg = files[4] ? JSON.parse(files[4]) : null;
var model = window.DEMO_MODEL;
var sig = window.DEMO_SIGNALS;

// bin(hz): engine bin of a frequency
function bin(hz) { return Math.round(hz * 2048 / SR); }

// near(a, hz): largest value of a within 2 bins of hz
function near(a, hz) {
    var k = bin(hz), top = -1e9;
    for (var i = Math.max(0, k - 2); i <= k + 2; i++) top = Math.max(top, a[i]);
    return top;
}

// sine(hz, amp): one loop of a sine
function sine(hz, amp) {
    var x = new Float32Array(LEN);
    for (var i = 0; i < LEN; i++) x[i] = amp * Math.sin(2 * Math.PI * hz * i / SR);
    return x;
}

// total(d): the cut of every bin (Smooth + Space)
function total(d) {
    var t = new Float64Array(1025);
    for (var i = 0; i < 1025; i++) t[i] = d[1][i] + d[2][i];
    return t;
}

var out = {};
if (check === "sine") {
    var s = sine(1500, 1);
    var m = model.create();
    var a = m.analyse({ main: s, sc: s, time: 1 });
    m.setScene({ main: s, sc: sine(3000, 0.5) });
    m.advance(0.5);
    out = { main: a.mainDb[64], sc: a.scDb[64], tilt: a.scWeightedDb[64] - a.scDb[64], view: [m.view[0][255], m.view[0][256], m.view[0][257]],
            viewSc: m.view[1][512], meta: [m.meta[0], m.meta[1], m.meta[2], m.meta[3], m.meta[4]] };
} else if (check === "signals") {
    sig.forEach(function (sc) {
        var r = { text: sc.text, label: sc.label, parts: {} };
        ["main", "sc"].forEach(function (key) {
            var x = sc[key];
            if (x === null) { r.parts[key] = null; return; }
            var peak = 0, step = 0, finite = true, rms = 0;
            for (var i = 0; i < x.length; i++) {
                if (!isFinite(x[i])) finite = false;
                peak = Math.max(peak, Math.abs(x[i]));
                rms += x[i] * x[i];
                if (i) step = Math.max(step, Math.abs(x[i] - x[i - 1]));
            }
            r.parts[key] = { len: x.length, finite: finite, peak: peak, rms: Math.sqrt(rms / x.length), step: step,
                             seam: Math.abs(x[0] - x[x.length - 1]) };
        });
        out[sc.id] = r;
    });
} else if (check === "gen_time") {
    var t0 = preciseTime();
    sig.forEach(function (sc) { var a = sc.main, b = sc.sc; });
    out = { seconds: preciseTime() - t0 };
} else if (check === "cuts") {
    // every 0.1 s of the loop: cut depths with the device defaults
    var mm = model.create();
    mm.setScene(arg.scene);
    var rows = [];
    for (var n = 0; n < 40; n++) {
        mm.advance(0.1);
        var tot = total(mm.disp);
        var mid = Array.prototype.slice.call(tot, bin(100), bin(8000)).sort(function (p, q) { return p - q; });
        var row = { t: mm.time, median: mid[mid.length >> 1], res: {}, smooth: {}, space: 0, max: mid[mid.length - 1] };
        arg.res.forEach(function (hz) { row.res[hz] = near(tot, hz); row.smooth[hz] = near(mm.disp[1], hz); });
        for (var i = 0; i < 1025; i++) row.space = Math.max(row.space, mm.disp[2][i]);
        rows.push(row);
    }
    out = { rows: rows };
} else if (check === "nosc") {
    var sc = sig.get("pad_lead");
    var mn = model.create();
    var best = 0, bestNo = 0;
    for (var t = 0.2; t < 4; t += 0.2) {
        var w = mn.analyse({ scene: "pad_lead", time: t });
        var wo = mn.analyse({ main: sc.main, sc: null, time: t });
        for (var j = 0; j < 1025; j++) { best = Math.max(best, w.disp[2][j]); bestNo = Math.max(bestNo, Math.abs(wo.disp[2][j])); }
    }
    out = { withSc: best, without: bestNo };
} else if (check === "seek") {
    var p = model.create(), q = model.create();
    p.setScene("pad_bass");
    p.seek(2);
    var first = Array.prototype.slice.call(total(p.disp));
    var metaFirst = Array.prototype.slice.call(p.meta);
    var keep = p.disp[0];
    q.setScene("pad_bass");
    q.advance(0.2); q.advance(0.2); q.seek(0.7);
    var other = Array.prototype.slice.call(total(q.disp));
    q.seek(2);
    var diff = 0, moved = 0;
    var second = total(q.disp);
    for (var k = 0; k < 1025; k++) { diff = Math.max(diff, Math.abs(second[k] - first[k])); moved = Math.max(moved, Math.abs(other[k] - first[k])); }
    for (var u = 0; u < 16; u++) diff = Math.max(diff, Math.abs(q.meta[u] - metaFirst[u]));
    p.seek(3.9);
    var at = p.time;
    for (var v = 0; v < 12; v++) p.advance(1 / 60);
    var wrapped = p.time;
    var t1 = preciseTime();
    p.advance(1000.5);
    out = { diff: diff, moved: moved, at: at, wrapped: wrapped, jumped: p.time, pause: preciseTime() - t1, same: keep === p.disp[0] };
} else if (check === "params") {
    var r = model.create();
    r.setScene("pad_lead");
    r.seek(1);
    var before = Math.max.apply(null, total(r.disp));
    r.setParam("smoothAmt", 0);
    r.setParam("spaceAmt", 0);
    r.setParam("outGainDb", -3);
    r.seek(1);
    var off = Math.max.apply(null, total(r.disp));
    r.setScene("ringing");
    var kept = Math.max.apply(null, total(r.disp));
    out = { before: before, off: off, kept: kept, scene: r.scene };
} else if (check === "controls") {
    out = { to: arg.map(function (c) { return model.toEngine(c[0], c[1]); }),
            back: arg.map(function (c) { return model.toEngine(c[0], c[1]).map(function (p) { return model.fromEngine(p[0], p[1]); }); }) };
} else if (check === "speed") {
    var sp = model.create();
    sp.setScene("pad_lead");
    sp.advance(0.2);
    var t2 = preciseTime();
    for (var h = 0; h < 600; h++) sp.advance(1 / 60);
    out = { msPerSecond: (preciseTime() - t2) * 1000 / 10 };
}
print(JSON.stringify(out));
