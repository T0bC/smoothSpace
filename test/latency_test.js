// latency_test.js - jsc test for latency.js (latency chain, TEMP pfft~ mutes, meta frame 8)
// What: loads latency.js with mocks for the Max js globals and checks the latency chain: LAT_P = N - 64 = 1984,
//       the pfft~ N in the patch source equals PFFT_N, the static patcher latency equals LAT_P, the runtime report is
//       always LAT_P (no mode switch, no mute of the audio pfft~), the TEMP CPU-test pfft~ mutes follow the CPU test,
//       and the latency is written to meta frame 8.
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

// the patch source: the audio pfft~ box has N = PFFT_N, the static patcher latency is LAT_P
var latSection = JSON.parse(read(ROOT + "src/patch/sections/08_latency.json"));
var pfftBoxes = latSection.boxes.filter(function (b) { return /^pfft~ smothe_fft~ /.test(b.box.text || ""); });
check(pfftBoxes.length === 1, "one audio pfft~ box in the latency section");
check(pfftBoxes[0].box.text === "pfft~ smothe_fft~ " + PFFT_N + " 4", "pfft~ box N matches PFFT_N: " + pfftBoxes[0].box.text);
var patcherJson = JSON.parse(read(ROOT + "src/patch/patcher.json"));
check(patcherJson.latency === LAT_P, "static patcher latency = LAT_P, got " + patcherJson.latency);

// the gen~ gain delay and the per-bin table derive from the same N and vector size (gen/main.genexpr), the table buffer holds N / 2 bins x 2 channels
var genText = read(ROOT + "gen/main.genexpr");
var genN = /^pfN = (\d+);/m.exec(genText), genVec = /^pfVec = (\d+);/m.exec(genText);
check(genN && Number(genN[1]) === PFFT_N, "gen~ pfN equals PFFT_N: " + (genN && genN[1]));
check(genVec && Number(genVec[1]) === SIGNAL_VECTOR, "gen~ pfVec equals SIGNAL_VECTOR: " + (genVec && genVec[1]));
var bufSection = JSON.parse(read(ROOT + "src/patch/sections/03_buffers.json"));
var binmapBoxes = bufSection.boxes.filter(function (b) { return /^buffer~ ---binmap /.test(b.box.text || ""); });
check(binmapBoxes.length === 1 && binmapBoxes[0].box.text === "buffer~ ---binmap @samps " + (PFFT_N / 2) + " @chans 2", "---binmap buffer is N / 2 x 2: " + JSON.stringify(binmapBoxes.map(function (b) { return b.box.text; })));

// ---- no mode switch any more
check(typeof procMode === "undefined" && typeof latencyFor === "undefined", "no procMode / latencyFor: the device is FFT only");

// ---- TEMP CPU-test mutes: [4096, 1024], 1 = muted
function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
check(eq(pfftMutes(0), [1, 1]), "CPU test Off: both extra pfft~ muted");
check(eq(pfftMutes(1), [0, 1]), "CPU test 1: FFT 4096");
check(eq(pfftMutes(2), [0, 0]), "CPU test 2: FFT 4096 + 1024");

// ---- messages: init, cpu test
meta("---meta");   // setup trigger: applies the state once
check(eq(latencySets, [["latency", 1984]]), "initial latency 1984");
check(outs.length === 2 && outs.every(function (o) { return o[1] === "mute" && o[2] === 1; }), "initial: both TEMP pfft~ muted, nothing sent to the audio pfft~");
check(eq(last(metaPokes), ["---meta", 1, 8, 1984]) && !metaPokes.some(function (p) { return p[2] === 7; }), "meta frame 8 = 1984, frame 7 untouched");

var n = outs.length;
meta("---meta");
check(outs.length === n && latencySets.length === 1, "unchanged state: no repeated mute / latency messages");

cpuTest(2);
check(eq(outs.slice(n), [[0, "mute", 0], [1, "mute", 0]]), "CPU test 2 un-mutes 4096 and 1024");
check(latencySets.length === 1 && eq(last(metaPokes), ["---meta", 1, 8, 1984]), "latency stays 1984 during the CPU test");
cpuTest(0);
check(eq(outs.slice(-2), [[0, "mute", 1], [1, "mute", 1]]), "CPU test Off mutes 4096 and 1024");
check(posts.length === 0, "Console silent: " + JSON.stringify(posts));
print("LATENCY TEST OK (" + latencySets.length + " latency write, " + outs.length + " mute messages)");
