// nodes_test.js - weight-curve mirror js/model/nodes.js against values computed by the real gen~ code
// What: test/nodes_cases.json holds nodeShape() results and node weights at FFT bin frequencies, produced by running
//       gen/fft_engine.genexpr (test/gen/node_cases.py writes it). This test feeds the same inputs to the JS functions.
// Why:  the drawn weight curve must be the one the audio engine applies.
// Run:  jsc test/nodes_test.js -- <project root>. Prints "NODES TEST OK".
var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var m = { exports: {} };
(new Function("module", "exports", read(ROOT + "js/model/nodes.js")))(m, m.exports);
var N = m.exports;
var C = JSON.parse(read(ROOT + "test/nodes_cases.json"));
var fails = [];
var worst = 0;
C.shape.forEach(function (c) { worst = Math.max(worst, Math.abs(N.shape(c[0], c[1], c[2], c[3]) - c[4])); });
if (!(C.shape.length > 200 && worst < 1e-9)) fails.push("shape worst error " + worst);
// weights at the frequencies of the FFT bins the case file holds
if (!(C.freqs && C.freqs.length >= 50 && C.weights.length === 4)) fails.push("case file lacks bin frequencies or node sets");
C.weights.forEach(function (cs, k) {
    var nodes = cs.nodes.map(function (n) { return { on: n[0], type: n[1], freq: n[2], amt: n[3], width: n[4] }; });
    var e = 0;
    (C.freqs || []).forEach(function (f, i) { e = Math.max(e, Math.abs(N.weight(nodes, f) - cs.w[i])); });
    if (!(e < 1e-9)) fails.push("weight set " + k + " error " + e);
});
// nodesFrom(): the six n<k>* Param echoes become node records in order
var p = {};
for (var k = 1; k <= 6; k++) { p["n" + k + "On"] = k % 2; p["n" + k + "Type"] = k % 3; p["n" + k + "Freq"] = 100 * k; p["n" + k + "Amt"] = k / 10; p["n" + k + "Width"] = k / 4; }
var got = N.nodesFrom(p);
if (!(got.length === 6 && got[3].on === 0 && got[3].type === 1 && got[3].freq === 400 && got[3].amt === 0.4 && got[3].width === 1)) fails.push("nodesFrom: " + JSON.stringify(got[3]));
if (fails.length) { print("NODES TEST FAILED: " + fails.join("; ")); quit(1); }
print("NODES TEST OK");
