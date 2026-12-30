// latency_test.js - jsc test for latency.js (latency chain, meta frame 8)
// What: loads latency.js with mocks for the Max js globals and checks the latency chain: the pfft~ N in the patch
//       source equals PFFT_N, the static patcher latency equals the default report 1984, the `vector` message
//       (signal vector size) sets the report to 2048 - vector (patcher attribute and meta frame 8), in either order
//       with `meta`, invalid sizes are ignored, the patcher attribute is not written before `ready` (the meta frame is),
//       and there is no readout (no outlet, no sample rate input).
// Why:  the pfft~ delay depends on the signal vector size, and the FFT size lives in several places (patch pfft~ box,
//       latency.js, patcher latency); this guards that they agree.
// Run:  jsc test/latency_test.js -- <project root>   (tools/run_tests.py does this)
// Prints "LATENCY TEST OK" on success, throws on the first failure.

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");

// ---- mocks of the Max js environment
var posts = [], outs = [], latencySets = [], metaPokes = [];
function post(s) { posts.push(String(s)); }
function outlet(n) { outs.push([n].concat(Array.prototype.slice.call(arguments, 1))); }
var patcher = { setattr: function (name, v) { latencySets.push([name, v]); } };
function Buffer(name) { this.name = name; }
Buffer.prototype.poke = function (ch, frame, v) { metaPokes.push([this.name, ch, frame, v]); };
var autowatch, inlets, outlets;   // Max js object properties (strict mode needs them to exist)
load(ROOT + "latency.js");

function check(cond, msg) { if (!cond) throw new Error("FAIL: " + msg + "\n outs=" + JSON.stringify(outs) + "\n sets=" + JSON.stringify(latencySets)); }
function last(a) { return a[a.length - 1]; }

function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

// ---- the constant chain
// the patch source: the audio pfft~ box has N = PFFT_N, the static patcher latency is the default report
check(PFFT_N === 2048, "N = 2048, got " + PFFT_N);
var latSection = JSON.parse(read(ROOT + "src/patch/sections/08_latency.json"));
var pfftBoxes = latSection.boxes.filter(function (b) { return /^pfft~ /.test(b.box.text || ""); });
check(pfftBoxes.length === 1, "one audio pfft~ box in the latency section");
check(pfftBoxes[0].box.text === "pfft~ smothe_engine_fft~ " + PFFT_N + " 4 0 1", "pfft~ box N matches PFFT_N: " + pfftBoxes[0].box.text);
var patcherJson = JSON.parse(read(ROOT + "src/patch/patcher.json"));
check(patcherJson.latency === 1984, "static patcher latency = 1984, got " + patcherJson.latency);

// ---- no mode switch
check(typeof procMode === "undefined" && typeof latencyFor === "undefined", "no procMode / latencyFor: the device is FFT only");

// ---- before ready only the meta frame is written; the first ready writes the attribute once; no outlet
check(typeof cpuTest === "undefined" && typeof pfftMutes === "undefined", "no CPU test code");
check(outlets === 0, "no outlet: no readout, got " + outlets);
check(typeof samplerate === "undefined", "no sample rate input (it only fed the readout)");
meta("---meta");
check(latencySets.length === 0, "meta before ready: no attribute write");
check(eq(last(metaPokes), ["---meta", 1, 8, 1984]) && !metaPokes.some(function (p) { return p[2] === 7; }), "meta frame 8 = 1984, frame 7 untouched");
ready();
check(eq(latencySets, [["latency", 1984]]), "first ready, no vector yet: one write, 1984");
ready();
meta("---meta");
check(latencySets.length === 1, "unchanged state: no repeated latency write");

// ---- the signal vector size sets the report: 2048 - vector, in the attribute and in meta frame 8
function expectReport(n, latency, writes, what) {
    vector(n);
    check(eq(last(latencySets), ["latency", latency]), what + ": attribute " + latency);
    check(eq(last(metaPokes), ["---meta", 1, 8, latency]), what + ": meta frame 8 " + latency + ", got " + JSON.stringify(last(metaPokes)));
    check(latencySets.length === writes, what + ": " + writes + " attribute writes");
}
expectReport(32, 2016, 2, "vector 32");
expectReport(64, 1984, 3, "vector 64 after 32");
expectReport(16, 2032, 4, "vector 16");
expectReport(16, 2032, 4, "repeated vector 16");
expectReport(1, 2047, 5, "smallest vector");
expectReport(2047, 1, 6, "largest vector");
expectReport(32, 2016, 7, "vector 32 again");

// ---- invalid sizes keep the last valid value, also for the next meta
[0, -32, 2048, 4096, 32.5, NaN, "abc"].forEach(function (bad) {
    var pokes = metaPokes.length;
    vector(bad);
    check(latencySets.length === 7, "invalid " + bad + ": no attribute write");
    check(metaPokes.length === pokes, "invalid " + bad + ": no meta write");
    meta("---meta");
    check(eq(last(metaPokes), ["---meta", 1, 8, 2016]) && latencySets.length === 7, "invalid " + bad + ": still 2016");
});

// ---- early vector and meta (fresh script state): no attribute write before ready, the meta frame is written
latencySets = []; metaPokes = [];
load(ROOT + "latency.js");
vector(32);
check(latencySets.length === 0, "vector before ready: no attribute write");
check(metaPokes.length === 0, "vector before meta: no poke without a buffer name");
meta("---meta");
check(eq(metaPokes, [["---meta", 1, 8, 2016]]), "meta after vector: frame 8 = 2016, got " + JSON.stringify(metaPokes));
vector(16);
vector(32);
check(eq(last(metaPokes), ["---meta", 1, 8, 2016]) && metaPokes.length === 3, "vector before ready still writes the meta frame");
check(latencySets.length === 0, "nothing written to the attribute before ready, got " + JSON.stringify(latencySets));
ready();
check(eq(latencySets, [["latency", 2016]]), "ready after an early vector: exactly one write, 2016");
ready();
check(latencySets.length === 1, "repeated ready: no second write");
vector(64);
check(eq(latencySets, [["latency", 2016], ["latency", 1984]]), "vector after ready: the attribute follows");

check(outs.length === 0, "no outlet messages: " + JSON.stringify(outs));
check(posts.length === 0, "Console silent: " + JSON.stringify(posts));
print("LATENCY TEST OK (" + latencySets.length + " latency write)");
