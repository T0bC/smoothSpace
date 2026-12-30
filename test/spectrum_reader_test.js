// spectrum_reader_test.js - js/model/spectrum_reader.js (engine display / meta buffers -> drawable arrays)
// What: the four display channels (reference, Smooth cut, Space cut, ducking; 1025 bins) are copied unchanged, the change flag
//       reports only visible differences, the auto display gain follows clamp(-12 - peak, 0, 40) with 1.5 s / 0.8 s
//       one-poles, the sidechain flag follows its peaks. A NaN or Inf input peak holds the gain.
//       A signal on the right channel only (main or sidechain) counts like the same signal on the left.
// Why:  the drawn cut must be the applied cut, and the view may repaint only when something changed.
// Run:  jsc test/spectrum_reader_test.js -- <project root>. Prints "SPECTRUM READER TEST OK".
var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var m = { exports: {} };
(new Function("module", "exports", read(ROOT + "js/model/spectrum_reader.js")))(m, m.exports);
var R = m.exports;
var fails = [];
function eq(a, b, msg, tol) { if (!(Math.abs(a - b) <= (tol || 1e-9))) fails.push(msg + ": " + a + " != " + b); }
function ok(c, msg) { if (!c) fails.push(msg); }
function disp(set) {        // set: [[channel, bin, value]]
    var d = [new Array(1025).fill(-50), new Array(1025).fill(0), new Array(1025).fill(0), new Array(1025).fill(0)];
    (set || []).forEach(function (s) { d[s[0]][s[1]] = s[2]; });
    return d;
}
function meta(dbIn, dbSc) { var l = function (d) { return d === null ? 0 : Math.pow(10, d / 20); }; return [l(dbIn), l(dbIn), l(dbSc === undefined ? null : dbSc), 0, 48000]; }

var d = disp([[0, 100, -20], [1, 100, 7], [1, 200, -4], [2, 1024, 6], [3, 300, 9]]);
var r = R.create();
ok(r.update(d, meta(-30), 0) === true && r.valid, "first update changes");
eq(r.S[100], -20, "reference"); eq(r.S[101], -50, "reference beside"); eq(r.sm[100], 7, "smooth cut"); eq(r.sm[200], -4, "boost stays negative");
eq(r.sp[1024], 6, "space cut, last bin"); eq(r.duck[300], 9, "ducking channel"); eq(r.sp[300], 0, "ducking is not the space cut");
ok(r.update(d, meta(-30), 0.033) === false, "unchanged data");
var arr = r.sm;
[[0, 1024, -49], [1, 0, 1], [2, 512, 1], [3, 700, 2]].forEach(function (s) {
    var d2 = disp([[0, 100, -20], [1, 100, 7], [1, 200, -4], [2, 1024, 6], [3, 300, 9], s]);
    ok(r.update(d2, meta(-30), 0.033) === true, "change in channel " + s[0]); r.update(d, meta(-30), 0.033);
});
ok(r.sm === arr, "no new arrays per update");
ok(r.update(disp([[0, 100, -20], [1, 100, 7.01], [1, 200, -4], [2, 1024, 6], [3, 300, 9]]), meta(-30), 0.033) === false, "below the change threshold");
// auto display gain: first signal snaps to the target
var g = R.create(); g.update(disp(), meta(-30), 0);
eq(g.off, 18, "snap: -12 - (-30)", 1e-6);
var g1 = R.create(); g1.update(disp(), meta(-6), 0); eq(g1.off, 0, "loud input: no gain");
var g2 = R.create(); g2.update(disp(), meta(-70), 0); eq(g2.off, 40, "gain limited to 40");
// step to -40 dB: peak follower a = 1 - exp(-dt/1.5), offset b = 1 - exp(-dt/0.8), both per call
var dt = 0.5, a = 1 - Math.exp(-dt / 1.5), b = 1 - Math.exp(-dt / 0.8);
var changed = g.update(disp(), meta(-40), dt);
var pk = -30 + a * (-40 + 30), off = 18 + b * ((-12 - pk) - 18);
ok(changed === true, "moving gain redraws"); eq(g.off, off, "one smoothing step", 1e-6);
for (var i = 0; i < 100; i++) g.update(disp(), meta(-40), 0.5);
eq(g.off, 28, "converges", 1e-6);
ok(g.update(disp(), meta(-40), 0.5) === false, "converged gain: no redraw");
// silence holds the offset and does not redraw once the data is the same
g.update(disp(), meta(null), 0.5);
ok(g.update(disp(), meta(null), 5) === false, "silence: no redraw"); eq(g.off, 28, "silence holds", 1e-6);
// manual offset
g.setOffset(6); ok(g.update(disp(), meta(-40), 0.5) === true && g.off === 6 && !g.isAuto(), "manual offset");
// the sidechain counts whenever it has signal
var c = R.create(); c.update(disp(), meta(-20, -20), 0); ok(c.sidechain === true, "sidechain signal");
ok(c.update(disp(), meta(-20), 0) === true && c.sidechain === false, "no SC signal");
// one side only: frames 0 / 1 = main left / right, 2 / 3 = sidechain left / right
[0, 1].forEach(function (side) {
    var name = side ? "right" : "left", peaks = [0, 0, 0, 0, 48000];
    peaks[side] = Math.pow(10, -30 / 20);
    var s = R.create(); s.update(disp(), peaks, 0);
    eq(s.off, 18, "main " + name + " only: gain from its peak", 1e-6); ok(s.sidechain === false, "main " + name + " only: no sidechain");
    peaks = [0, 0, 0, 0, 48000]; peaks[2 + side] = 0.1;
    s = R.create(); s.update(disp(), peaks, 0);
    ok(s.sidechain === true, "sidechain " + name + " only: detected"); ok(s.off === 0, "sidechain " + name + " only: no main gain: " + s.off);
    ok(s.update(disp(), [0, 0, 0, 0, 48000], 0.033) === true && s.sidechain === false, "sidechain " + name + " gone: redraw");
});
// a quiet sidechain (-60 dB) still counts
var q = R.create(); q.update(disp(), meta(-20, -60), 0); ok(q.sidechain === true, "sidechain at -60 dB");
// the moving gain stops at 40 dB as well
var lim = R.create(); lim.update(disp(), meta(-30), 0);
for (var j = 0; j < 100; j++) lim.update(disp(), meta(-70), 0.5);
eq(lim.off, 40, "moving gain limited to 40", 1e-6);
// back to automatic after a manual offset: the next frame snaps to the input
g.setOffset(null); g.update(disp(), meta(-20), 0.033);
ok(g.isAuto(), "automatic again"); eq(g.off, 8, "automatic again: snap", 1e-6);
// short / missing buffers
var e = R.create();
ok(e.update([], meta(-20), 0) === false && e.update(null, meta(-20), 0) === false && e.update([[1], [1], [1], [1]], meta(-20), 0) === false && e.update(disp().slice(0, 3), meta(-20), 0) === false && !e.valid, "no data: nothing");
// a NaN / Inf input peak holds the display gain, as the first frame and after a settled gain
[Infinity, NaN].forEach(function (bad) {
    var badMeta = [bad, bad, 0, 0, 48000];
    var h = R.create(); h.update(disp(), badMeta, 0.5);
    ok(h.off === 0, bad + " first: gain holds: " + h.off);
    h.update(disp(), meta(-30), 0.5); eq(h.off, 18, bad + " first: clean frame snaps", 1e-6);
    ok(h.update(disp(), meta(-30), 0.5) === false, bad + " first: settled, no redraw");
    ok(h.update(disp(), badMeta, 0.5) === false, bad + " settled: no redraw");
    eq(h.off, 18, bad + " settled: gain holds", 1e-6);
    h.update(disp(), meta(-40), dt); eq(h.off, off, bad + " settled: one smoothing step after it", 1e-6);
    for (var i = 0; i < 100; i++) h.update(disp(), meta(-40), 0.5);
    eq(h.off, 28, bad + " settled: converges", 1e-6);
    ok(h.update(disp(), meta(-40), 0.5) === false, bad + " settled: converged, no redraw");
});
if (fails.length) { print("SPECTRUM READER TEST FAILED: " + fails.join("; ")); quit(1); }
print("SPECTRUM READER TEST OK");
