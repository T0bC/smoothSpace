// spectrum_reader_test.js - js/model/spectrum_reader.js (spec / meta buffers -> drawable arrays)
// What: synthetic spec frames (60 bands x 6 fields: L, S, r_smooth, r_space, Lsc, w) and meta peaks. Expected cuts follow
//       the gen~ rule r = clamp(r_smooth + r_space, -Max Boost, Max Cut) * Mix (gen/lib/control.genexpr step 6), the auto
//       display gain follows clamp(-12 - peak, 0, 40) with 1.5 s / 0.8 s one-poles.
// Why:  the drawn cut must be the applied cut, and the view may repaint only when something changed.
// Run:  jsc test/spectrum_reader_test.js -- <project root>. Prints "SPECTRUM READER TEST OK".
var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var m = { exports: {} };
(new Function("module", "exports", read(ROOT + "js/model/spectrum_reader.js")))(m, m.exports);
var R = m.exports;
var fails = [];
function eq(a, b, msg, tol) { if (!(Math.abs(a - b) <= (tol || 1e-9))) fails.push(msg + ": " + a + " != " + b); }
function ok(c, msg) { if (!c) fails.push(msg); }
function spec(bands) {   // bands: {index: [L, S, rs, rp, Lsc, w]}; others silent
    var a = [];
    for (var i = 0; i < 60; i++) { var b = bands[i] || [-60, -60, 0, 0, -120, 1]; for (var k = 0; k < 6; k++) a.push(b[k]); }
    return a;
}
function meta(dbIn, dbSc) { var l = function (d) { return d === null ? 0 : Math.pow(10, d / 20); }; return [l(dbIn), l(dbIn), l(dbSc === undefined ? null : dbSc), 0, 48000]; }
var P = { mixAmt: 1, maxCutDb: 12, maxBoostDb: 6, spaceAmt: 0, scAnalyse: 0 };
function params(o) { var p = {}, k; for (k in P) p[k] = P[k]; for (k in o) p[k] = o[k]; return p; }

var s = spec({ 10: [-20, -30, 7, 0, -120, 1], 20: [-20, -15, -4, 0, -120, 1], 30: [-10, -20, 8, 9, -120, 1], 40: [-30, -20, -3, 5, -120, 1] });
var r = R.create();
ok(r.update(s, meta(-30), params({}), 0) === true, "first update changes");
eq(r.cs[10], 7, "smooth cut"); eq(r.outDb[10], -27, "out = L - cut");
eq(r.bs[20], 4, "boost"); eq(r.cs[20], 0, "boost is no cut"); eq(r.outDb[20], -16, "out = L + boost");
eq(r.cs[30], 8, "smooth part stays"); eq(r.cp[30], 4, "space trimmed to Max Cut 12"); eq(r.outDb[30], -22, "clamped total");
eq(r.bs[40], 3, "boost kept"); eq(r.cp[40], 5, "space over boost"); eq(r.outDb[40], -32, "net -3 + 5 = 2 dB");
eq(r.maxCut, 12, "max cut"); eq(r.maxBand, 30, "max band");
ok(r.anyS && r.anyB && r.anyP, "flags");
// Mix scales every part after the clamp
var r2 = R.create(); r2.update(s, meta(-30), params({ mixAmt: 0.5 }), 0);
eq(r2.cs[30], 4, "mix smooth"); eq(r2.cp[30], 2, "mix space"); eq(r2.outDb[30], -16, "mix out"); eq(r2.bs[20], 2, "mix boost");
// change detection: same data = no change; data or a relevant parameter = change
ok(r.update(s, meta(-30), params({}), 0.033) === false, "unchanged data");
ok(r.update(s, meta(-30), params({ mixAmt: 0.5 }), 0.033) === true, "mix change");
var s2 = s.slice(); s2[6 * 5] = -55;
ok(r.update(s2, meta(-30), params({ mixAmt: 0.5 }), 0.033) === true, "one level changed");
ok(r.update(s2, meta(-30), params({ mixAmt: 0.5 }), 0.033) === false, "settles again");
// auto display gain: first signal snaps to the target
var g = R.create(); g.update(spec({}), meta(-30), params({}), 0);
eq(g.off, 18, "snap: -12 - (-30)", 1e-6);
var g1 = R.create(); g1.update(spec({}), meta(-6), params({}), 0); eq(g1.off, 0, "loud input: no gain");
var g2 = R.create(); g2.update(spec({}), meta(-70), params({}), 0); eq(g2.off, 40, "gain limited to 40");
// step to -40 dB: peak follower a = 1 - exp(-dt/1.5), offset b = 1 - exp(-dt/0.8), both per call
var dt = 0.5, a = 1 - Math.exp(-dt / 1.5), b = 1 - Math.exp(-dt / 0.8);
var changed = g.update(spec({}), meta(-40), params({}), dt);
var pk = -30 + a * (-40 + 30), off = 18 + b * ((-12 - pk) - 18);
ok(changed === true, "moving gain redraws"); eq(g.off, off, "one smoothing step", 1e-6);
for (var i = 0; i < 100; i++) g.update(spec({}), meta(-40), params({}), 0.5);
eq(g.off, 28, "converges", 1e-6);
ok(g.update(spec({}), meta(-40), params({}), 0.5) === false, "converged gain: no redraw");
// silence holds the offset and does not redraw once the data is the same
g.update(spec({}), meta(null), params({}), 0.5);
ok(g.update(spec({}), meta(null), params({}), 5) === false, "silence: no redraw"); eq(g.off, 28, "silence holds", 1e-6);
// sidechain only counts as routed with SC signal and a running bank
var c = R.create(); c.update(spec({}), meta(-20, -20), params({}), 0); ok(c.sidechain === false, "Space 0: bank idle");
c.update(spec({}), meta(-20, -20), params({ spaceAmt: 0.5 }), 0); ok(c.sidechain === true, "routed");
c.update(spec({}), meta(-20), params({ spaceAmt: 0.5 }), 0); ok(c.sidechain === false, "no SC signal");
// short / missing buffers
var e = R.create(); ok(e.update([], [], params({}), 0) === false && e.valid === false, "no data: nothing");
// tracking notches: slot depth (dB) adds to the Smooth cut of the nearest band (engine: band gain dB + notch dB, not re-clamped)
var ns = spec({ 10: [-20, -30, 7, 0, -120, 1], 30: [-10, -20, 12, 0, -120, 1], 31: [-10, -20, -3, 0, -120, 1] });
var nr = R.create();
var none = { idx: [0, 0, 0, 0, 0, 0], db: [0, 0, 0, 0, 0, 0] };
nr.update(ns, meta(-30), params({}), 0, none);
eq(nr.cs[10], 7, "no slot: cut unchanged");
ok(nr.update(ns, meta(-30), params({}), 0.033, { idx: [10.4, 29.6, 31, 0, 0, 0], db: [3, 2, 5, 0, 0, 0] }) === true, "new slots redraw");
eq(nr.cs[10], 10, "10.4 -> band 10"); eq(nr.outDb[10], -30, "level includes the notch");
eq(nr.cs[30], 14, "29.6 -> band 30, beyond Max Cut like the engine");
eq(nr.cs[31], 5, "notch over a boosted band"); eq(nr.bs[31], 3, "boost kept"); eq(nr.outDb[31], -12, "net +3 - 5");
eq(nr.maxCut, 14, "max cut includes the notch"); eq(nr.maxBand, 30, "max notch band"); ok(nr.anyS, "cut flag");
eq(nr.cs[0], 0, "depth 0 slot (index 0) adds nothing");
ok(nr.update(ns, meta(-30), params({}), 0.033, { idx: [10.3, 29.6, 31, 0, 0, 0], db: [3.02, 2, 5, 0, 0, 0] }) === false, "below the change threshold");
ok(nr.update(ns, meta(-30), params({}), 0.033, { idx: [12, 29.6, 31, 0, 0, 0], db: [3, 2, 5, 0, 0, 0] }) === true, "slot moved");
eq(nr.cs[10], 7, "old band released"); eq(nr.cs[12], 3, "new band");
ok(nr.update(ns, meta(-30), params({}), 0.033) === true && nr.cs[12] === 0, "no gains: no notches");
if (fails.length) { print("SPECTRUM READER TEST FAILED: " + fails.join("; ")); quit(1); }
print("SPECTRUM READER TEST OK");
