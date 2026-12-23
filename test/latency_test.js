// latency_test.js - jsc test for latency.js (latency chain, meta frame 8)
// What: loads latency.js with mocks for the Max js globals and checks the latency chain: LAT_P = N - 64 = 1984,
//       the pfft~ N in the patch source equals PFFT_N, the static patcher latency equals LAT_P, the runtime report is
//       always LAT_P (no mode switch), and the latency is written to meta frame 8.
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

// ---- the setup message applies the state once; no outlet, no CPU test leftovers
function eq(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
check(typeof cpuTest === "undefined" && typeof pfftMutes === "undefined", "no CPU test code");
check(outlets === 1, "one outlet (readout text), got " + outlets);
meta("---meta");
check(eq(latencySets, [["latency", 1984]]), "initial latency 1984");
check(outs.length === 0, "no outlet messages: " + JSON.stringify(outs));
check(eq(last(metaPokes), ["---meta", 1, 8, 1984]) && !metaPokes.some(function (p) { return p[2] === 7; }), "meta frame 8 = 1984, frame 7 untouched");
meta("---meta");
check(latencySets.length === 1, "unchanged state: no repeated latency write");
check(posts.length === 0, "Console silent: " + JSON.stringify(posts));
// readout: 1984 samples in ms at the current sample rate, sent only when the text changes
samplerate(48000);
check(eq(outs, [[0, "set", 41, "ms"]]), "48 kHz -> 41 ms");
samplerate(48000);
check(outs.length === 1, "same rate: nothing");
samplerate(44100); samplerate(96000);
check(eq(outs.slice(1), [[0, "set", 45, "ms"], [0, "set", 21, "ms"]]), "44.1 kHz -> 45 ms, 96 kHz -> 21 ms");
samplerate(0);
check(outs.length === 3, "audio off (rate 0): readout kept");
check(posts.length === 0, "Console silent");
print("LATENCY TEST OK (" + latencySets.length + " latency write)");
