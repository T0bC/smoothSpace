// latency_test.js - jsc test for latency.js (latency chain, pfft~ mutes, meta frames)
// What: loads latency.js with mocks for the Max js globals and checks the latency chain: LAT_P = N - 64 = 1984,
//       the pfft~ N in the patch source equals PFFT_N, the static patcher latency is the Zero value (0), Zero / Precise
//       set the patcher latency at run time, the pfft~ mutes follow Mode and the TEMP CPU test, and mode / latency
//       are written to meta frames 7 / 8.
// Why:  the latency constant lives in several places (patch pfft~ box, latency.js, patcher latency); this guards that
//       they agree.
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

// ---- the constant chain
check(LAT_P === 1984, "LAT_P = 1984 (N 2048 - 64), got " + LAT_P);
check(PFFT_N === 2048 && SIGNAL_VECTOR === 64, "N / vector size");
check(latencyFor(0) === 0 && latencyFor(1) === 1984, "latencyFor");

// the patch source: the Precise pfft~ box has N = PFFT_N, the static patcher latency is the Zero value
var modeSection = JSON.parse(read(ROOT + "src/patch/sections/08_mode_latency.json"));
var pfftBoxes = modeSection.boxes.filter(function (b) { return /^pfft~ smothe_fft~ /.test(b.box.text || ""); });
check(pfftBoxes.length === 1, "one Precise pfft~ box in the mode section");
check(pfftBoxes[0].box.text === "pfft~ smothe_fft~ " + PFFT_N + " 4", "pfft~ box N matches PFFT_N: " + pfftBoxes[0].box.text);
var patcherJson = JSON.parse(read(ROOT + "src/patch/patcher.json"));
check(patcherJson.latency === latencyFor(0), "static patcher latency = Zero latency");

// ---- pfft~ mutes: [2048, 4096, 1024], 1 = muted
function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
check(eq(pfftMutes(0, 0), [1, 1, 1]), "Zero, Off: all muted");
check(eq(pfftMutes(1, 0), [0, 1, 1]), "Precise, Off: only 2048");
check(eq(pfftMutes(0, 1), [1, 1, 1]), "Zero, Cascade: all muted");
check(eq(pfftMutes(0, 2), [0, 1, 1]), "Zero, FFT 2048");
check(eq(pfftMutes(0, 3), [1, 0, 1]), "Zero, FFT 4096");
check(eq(pfftMutes(0, 4), [1, 0, 0]), "Zero, FFT 4096+1024");
check(eq(pfftMutes(1, 4), [0, 0, 0]), "Precise, FFT 4096+1024");

// ---- messages: init, mode switch, cpu test
meta("---meta");   // setup trigger: applies the state once
check(eq(latencySets, [["latency", 0]]), "initial latency 0");
check(outs.length === 3 && outs.every(function (o) { return o[1] === "mute" && o[2] === 1; }), "initial: all three pfft~ muted");
check(eq(last(metaPokes), ["---meta", 1, 8, 0]) && metaPokes.some(function (p) { return eq(p, ["---meta", 1, 7, 0]); }), "meta frames 7 / 8 = 0 / 0");

procMode(1);
check(eq(last(latencySets), ["latency", 1984]), "Precise sets latency 1984");
check(eq(last(outs), [0, "mute", 0]), "Precise un-mutes pfft~ 2048");
check(metaPokes.some(function (p) { return eq(p, ["---meta", 1, 7, 1]); }) && eq(last(metaPokes), ["---meta", 1, 8, 1984]), "meta frames 7 / 8 = 1 / 1984");

var n = outs.length;
procMode(1);
check(outs.length === n && latencySets.length === 2, "unchanged mode: no repeated mute / latency messages");

cpuTest(4);
check(eq(outs.slice(n), [[1, "mute", 0], [2, "mute", 0]]), "CPU test 4 un-mutes 4096 and 1024");
procMode(0);
check(eq(last(latencySets), ["latency", 0]), "Zero sets latency 0");
check(eq(last(outs), [0, "mute", 1]), "Zero re-mutes pfft~ 2048 (CPU test 4 keeps the others on)");
cpuTest(0);
check(eq(outs.slice(-2), [[1, "mute", 1], [2, "mute", 1]]), "CPU test Off mutes 4096 and 1024");
check(posts.length === 0, "Console silent: " + JSON.stringify(posts));
print("LATENCY TEST OK (" + latencySets.length + " latency writes, " + outs.length + " mute messages)");
