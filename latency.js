/*
 * latency.js - classic `js` object: reported latency, pfft~ mute switches, mode / latency into the meta buffer.
 *
 * What: follows the Mode menu (0 Zero Latency, 1 Precise) and sets the patcher `latency` attribute at run time:
 *       Zero -> 0, Precise -> LAT_P = PFFT_N - SIGNAL_VECTOR (the delay a pfft~ has inside a Live device).
 *       Live re-compensates at once when the value changes. It also mutes every pfft~ that is not needed
 *       (no FFT CPU while bypassed) and writes mode (frame 7) and reported latency (frame 8) into the meta buffer.
 * Why:  the Precise path delays the audio by the FFT frame; Live (and every device that reads the latency of the
 *       devices before it) must know it. LAT_P is the single constant of the latency chain: the pfft~ N in the
 *       patch, this file and the unit test must agree.
 *
 * Messages in:  meta <name> (resolved name of the meta buffer; also applies the current state once: the setup
 *                 trigger sends it at load),
 *               procMode <0|1> (Mode menu),
 *               cpuTest <0..4> (TEMP, CPU measuring menu; see the TEMP block below).
 * Outlets (all `mute <0|1>` messages to a pfft~ left inlet): 0 -> pfft~ 2048 (Precise audio path),
 *       1 -> pfft~ 4096 (TEMP), 2 -> pfft~ 1024 (TEMP).
 * Constants: PFFT_N = 2048 (MUST match the `pfft~ smothe_fft~ 2048 4` box), SIGNAL_VECTOR = 64 (measured pfft~
 *       delay is N - 64). Console: errors only (DEBUG for info lines).
 * Pattern of the runtime latency switch and the pfft~ mute from the Linear crossover support of duckScope.
 * Verified in duckScope; not yet loaded in the template.
 *
 * TEMP (CPU measuring, remove before release): cpuTest picks ONE extra load to run. 0 Off, 1 Cascade (gen~, no
 *       pfft~), 2 FFT 2048 (the Precise pfft~, un-muted), 3 FFT 4096, 4 FFT 4096 + 1024. Only pfftMutes() and the
 *       cpuTest handler belong to it.
 */

"use strict";
// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 1;
outlets = 3;
var self = this;   // the js object (strict mode: a plain function call has no `this`)

var DEBUG = (typeof DEBUG_ON !== "undefined") ? DEBUG_ON : false;  // informational Console output (tests set DEBUG_ON); errors always print

var PFFT_N = 2048;                       // FFT size of the Precise pfft~ (MUST match the pfft~ box)
var SIGNAL_VECTOR = 64;                  // signal vector size in a Live device (pfft~ delay = N - this)
var LAT_P = PFFT_N - SIGNAL_VECTOR;      // reported latency of the Precise mode (1984 samples)
var META_MODE = 7, META_LATENCY = 8;     // frames of the meta buffer

var procModeVal = 0;                     // 0 Zero Latency, 1 Precise
var cpuTestVal = 0;                      // TEMP: 0 Off .. 4 FFT 4096 + 1024
var metaName = "";                       // resolved meta buffer name ("" = not known yet)
var lastLatency = -1;                    // last value sent to the patcher (-1 = none yet)
var lastMutes = [-1, -1, -1];            // last mute value sent per outlet

/* Reported latency in samples for a mode (0 Zero Latency -> 0, otherwise Precise -> LAT_P). */
function latencyFor(m) {
    return Number(m) ? LAT_P : 0;
}

/* [mute for pfft~ 2048, 4096, 1024] (1 = muted) for a mode and the TEMP CPU test. The 2048 runs for the Precise
 * audio path and for CPU test 2; the 4096 for tests 3 and 4; the 1024 for test 4 only. */
function pfftMutes(m, cpu) {
    var c = Number(cpu);
    return [(Number(m) || c === 2) ? 0 : 1, (c === 3 || c === 4) ? 0 : 1, (c === 4) ? 0 : 1];
}

/* Write the patcher latency attribute (guarded: no patcher in the unit test). Only when the value changed. */
function applyLatency(n) {
    if (n === lastLatency) return;
    lastLatency = n;
    if (typeof self.patcher !== "undefined" && self.patcher) self.patcher.setattr("latency", n);
    if (DEBUG) post("smotheSpace: latency " + n + "\n");
}

/* Write mode and reported latency into the meta buffer (guarded: needs the resolved name and the Buffer object). */
function publishMeta() {
    if (!metaName || typeof Buffer === "undefined") return;
    try {
        var b = new Buffer(metaName);
        b.poke(1, META_MODE, procModeVal ? 1 : 0);
        b.poke(1, META_LATENCY, latencyFor(procModeVal));
    } catch (e) {
        post("smotheSpace: latency.js: meta buffer write failed: " + e + "\n");
    }
}

/* Apply the whole state: latency, pfft~ mutes (only the ones that changed), meta frames. */
function apply() {
    applyLatency(latencyFor(procModeVal));
    var m = pfftMutes(procModeVal, cpuTestVal);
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

/* procMode <0|1>: Mode menu (0 Zero Latency, 1 Precise). */
function procMode(v) {
    procModeVal = Number(v) ? 1 : 0;
    apply();
}

/* cpuTest <0..4>: TEMP CPU measuring menu. */
function cpuTest(v) {
    cpuTestVal = Math.max(0, Math.min(4, Math.round(Number(v)) || 0));
    apply();
}
