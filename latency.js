/*
 * latency.js - classic `js` object: reported latency, TEMP CPU-test pfft~ mutes, latency into the meta buffer.
 *
 * What: sets the patcher `latency` attribute to LAT_P = PFFT_N - SIGNAL_VECTOR (the delay a pfft~ has inside a Live
 *       device; the device is FFT only, so the latency is always this value) and writes it into the meta buffer
 *       (frame 8). It also mutes the two extra pfft~ of the TEMP CPU test while that test is off.
 * Why:  the FFT path delays the audio by the FFT frame; Live (and every device that reads the latency of the devices
 *       before it) must know it. LAT_P is the single constant of the latency chain: the pfft~ N in the patch, the
 *       static patcher latency, this file and the unit test must agree.
 *
 * Messages in:  meta <name> (resolved name of the meta buffer; also applies the state once: the setup trigger sends it
 *                 at load),
 *               cpuTest <0..2> (TEMP, CPU measuring menu; see the TEMP block below).
 * Outlets (all `mute <0|1>` messages to a pfft~ left inlet): 0 -> pfft~ 4096 (TEMP), 1 -> pfft~ 1024 (TEMP).
 * Constants: PFFT_N = 2048 (MUST match the `pfft~ smothe_fft~ 2048 4` box), SIGNAL_VECTOR = 64 (measured pfft~
 *       delay is N - 64). Console: errors only (DEBUG for info lines).
 * Pattern of the runtime latency report and the pfft~ mute from the Linear crossover support of duckScope.
 * Verified in duckScope; not yet loaded in the template.
 *
 * TEMP (CPU measuring, remove before release): cpuTest picks ONE extra load to run on top of the audio pfft~:
 *       0 Off, 1 FFT 4096, 2 FFT 4096 + 1024. Only pfftMutes() and the cpuTest handler belong to it.
 */

"use strict";
// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 1;
outlets = 2;
var self = this;   // the js object (strict mode: a plain function call has no `this`)

var DEBUG = (typeof DEBUG_ON !== "undefined") ? DEBUG_ON : false;  // informational Console output (tests set DEBUG_ON); errors always print

var PFFT_N = 2048;                       // FFT size of the audio pfft~ (MUST match the pfft~ box)
var SIGNAL_VECTOR = 64;                  // signal vector size in a Live device (pfft~ delay = N - this)
var LAT_P = PFFT_N - SIGNAL_VECTOR;      // reported latency (1984 samples)
var META_LATENCY = 8;                    // frame of the meta buffer

var cpuTestVal = 0;                      // TEMP: 0 Off, 1 FFT 4096, 2 FFT 4096 + 1024
var metaName = "";                       // resolved meta buffer name ("" = not known yet)
var lastLatency = -1;                    // last value sent to the patcher (-1 = none yet)
var lastMutes = [-1, -1];                // last mute value sent per outlet

/* [mute for the TEMP pfft~ 4096, 1024] (1 = muted) for a CPU test: the 4096 runs for tests 1 and 2, the 1024 for test 2 only. */
function pfftMutes(cpu) {
    var c = Number(cpu);
    return [(c === 1 || c === 2) ? 0 : 1, (c === 2) ? 0 : 1];
}

/* Write the patcher latency attribute (guarded: no patcher in the unit test). Only when the value changed. */
function applyLatency(n) {
    if (n === lastLatency) return;
    lastLatency = n;
    if (typeof self.patcher !== "undefined" && self.patcher) self.patcher.setattr("latency", n);
    if (DEBUG) post("smotheSpace: latency " + n + "\n");
}

/* Write the reported latency into the meta buffer (guarded: needs the resolved name and the Buffer object). */
function publishMeta() {
    if (!metaName || typeof Buffer === "undefined") return;
    try {
        var b = new Buffer(metaName);
        b.poke(1, META_LATENCY, LAT_P);
    } catch (e) {
        post("smotheSpace: latency.js: meta buffer write failed: " + e + "\n");
    }
}

/* Apply the whole state: latency, TEMP pfft~ mutes (only the ones that changed), meta frame. */
function apply() {
    applyLatency(LAT_P);
    var m = pfftMutes(cpuTestVal);
    for (var i = 0; i < m.length; i++) {
        if (m[i] !== lastMutes[i]) {
            lastMutes[i] = m[i];
            outlet(i, "mute", m[i]);
        }
    }
    publishMeta();
}

/* meta <name>: resolved meta buffer name; the setup trigger sends it at load, so it also applies the state once. */
function meta(name) {
    metaName = String(name);
    apply();
}

/* cpuTest <0..2>: TEMP CPU measuring menu. */
function cpuTest(v) {
    cpuTestVal = Math.max(0, Math.min(2, Math.round(Number(v)) || 0));
    apply();
}
