/*
 * latency.js - classic `js` object: reported latency, latency into the meta buffer and the latency readout.
 *
 * What: sets the patcher `latency` attribute to LAT_P = PFFT_N - SIGNAL_VECTOR (the delay a pfft~ has inside a Live
 *       device; the device is FFT only, so the latency is always this value) and writes it into the meta buffer
 *       (frame 8) and gives the readout its text in ms at the current sample rate.
 * Why:  the FFT path delays the audio by the FFT frame; Live (and every device that reads the latency of the devices
 *       before it) must know it. LAT_P is the single constant of the latency chain: the pfft~ N in the patch, the
 *       static patcher latency, this file and the unit test must agree.
 *
 * Messages in:  meta <name> (resolved name of the meta buffer; also applies the state once: the setup trigger sends it
 *                 at load); samplerate <Hz> (from dspstate~; 0 while audio is off is ignored).
 * Outlets:      0 -> `set <ms> ms` for the readout comment, only when the number changes.
 * Constants: PFFT_N = 2048 (MUST match the `pfft~ smothe_fft~ 2048 4` box), SIGNAL_VECTOR = 64 (measured pfft~
 *       delay is N - 64). Console: errors only (DEBUG for info lines).
 * Pattern of the runtime latency report from the Linear crossover support of duckScope.
 * Verified in duckScope; not yet loaded in the template.
 */

"use strict";
// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 1;
outlets = 1;
var self = this;   // the js object (strict mode: a plain function call has no `this`)

var DEBUG = (typeof DEBUG_ON !== "undefined") ? DEBUG_ON : false;  // informational Console output (tests set DEBUG_ON); errors always print

var PFFT_N = 2048;                       // FFT size of the audio pfft~ (MUST match the pfft~ box)
var SIGNAL_VECTOR = 64;                  // signal vector size in a Live device (pfft~ delay = N - this)
var LAT_P = PFFT_N - SIGNAL_VECTOR;      // reported latency (1984 samples)
var META_LATENCY = 8;                    // frame of the meta buffer

var metaName = "";                       // resolved meta buffer name ("" = not known yet)
var lastLatency = -1;                    // last value sent to the patcher (-1 = none yet)
var lastMs = -1;                         // last readout value in ms (-1 = none yet)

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

/* Apply the whole state: latency and meta frame. */
function apply() {
    applyLatency(LAT_P);
    publishMeta();
}

/* meta <name>: resolved meta buffer name; the setup trigger sends it at load, so it also applies the state once. */
function meta(name) {
    metaName = String(name);
    apply();
}

/* samplerate <Hz>: the latency in whole ms for the readout. */
function samplerate(sr) {
    sr = Number(sr);
    if (!(sr > 0)) return;
    var ms = Math.round(LAT_P * 1000 / sr);
    if (ms === lastMs) return;
    lastMs = ms;
    outlet(0, "set", ms, "ms");
}
