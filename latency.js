/*
 * latency.js - classic `js` object: reported latency and latency into the meta buffer.
 *
 * What: sets the patcher `latency` attribute to PFFT_N - signal vector size (the delay a pfft~ has inside a Live
 *       device; the device is FFT only) and writes the same value into the meta buffer (frame 8).
 * Why:  the FFT path delays the audio by the FFT frame minus one signal vector; Live (and every device that reads the
 *       latency of the devices before it) must know it. The pfft~ N in the patch, the static patcher latency
 *       (the report for the default vector), this file and the unit test must agree.
 *
 * Messages in:  meta <name> (resolved name of the meta buffer; stores it and writes the meta frame: the setup trigger
 *                 sends it at load).
 *               ready (from live.thisdevice: the device is ready). Live refuses the latency attribute before that, so
 *                 nothing is written to it until then; ready writes the current value.
 *               vector <n> (signal vector size in samples, from dspstate~; integer 1 <= n < PFFT_N, anything else is
 *                 ignored). May arrive before or after meta.
 * Outlets:      none.
 * Constants: PFFT_N = 2048 (MUST match the `pfft~ smothe_engine_fft~ 2048 4 0 1` box), DEFAULT_VECTOR = 64 (used until
 *       a `vector` message arrives: report 1984). Console: errors only (DEBUG for info lines).
 * Pattern of the runtime latency report from the Linear crossover support of duckScope.
 */

"use strict";
// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 1;
outlets = 0;
var self = this;   // the js object (strict mode: a plain function call has no `this`)

var DEBUG = (typeof DEBUG_ON !== "undefined") ? DEBUG_ON : false;  // informational Console output (tests set DEBUG_ON); errors always print

var PFFT_N = 2048;                       // FFT size of the audio pfft~ (MUST match the pfft~ box)
var DEFAULT_VECTOR = 64;                 // signal vector size assumed until the patch reports it
var META_LATENCY = 8;                    // frame of the meta buffer

var metaName = "";                       // resolved meta buffer name ("" = not known yet)
var deviceReady = false;                 // true once `ready` has arrived
var vectorSize = DEFAULT_VECTOR;         // last valid signal vector size
var lastLatency = -1;                    // last value sent to the patcher (-1 = none yet)

/* Reported latency: the pfft~ delay at the current signal vector size. */
function latency() {
    return PFFT_N - vectorSize;
}

/* Write the patcher latency attribute (guarded: no patcher in the unit test). Only once the device is ready and when
 * the value changed. */
function applyLatency(n) {
    if (!deviceReady || n === lastLatency) return;
    lastLatency = n;
    if (typeof self.patcher !== "undefined" && self.patcher) self.patcher.setattr("latency", n);
    if (DEBUG) post("smotheSpace: latency " + n + "\n");
}

/* Write the reported latency into the meta buffer (guarded: needs the resolved name and the Buffer object). */
function publishMeta() {
    if (!metaName || typeof Buffer === "undefined") return;
    try {
        var b = new Buffer(metaName);
        b.poke(1, META_LATENCY, latency());
    } catch (e) {
        post("smotheSpace: latency.js: meta buffer write failed: " + e + "\n");
    }
}

/* Apply the whole state: latency and meta frame. */
function apply() {
    applyLatency(latency());
    publishMeta();
}

/* meta <name>: resolved meta buffer name; the setup trigger sends it at load, so the meta frame is written then. */
function meta(name) {
    metaName = String(name);
    apply();
}

/* ready: the device is ready; from now on the latency attribute is written. */
function ready() {
    deviceReady = true;
    apply();
}

/* vector <n>: signal vector size; a valid value is kept and applies the state, others are ignored. */
function vector(n) {
    if (typeof n !== "number" || n % 1 !== 0 || n < 1 || n >= PFFT_N) return;
    vectorSize = n;
    apply();
}
