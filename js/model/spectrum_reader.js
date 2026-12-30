/*
 spectrum_reader.js  --  turns the engine's display buffer into the arrays the view draws

 WHAT   create() returns a reader; update(disp, meta, dt) takes the four channels peeked from the display buffer
        (1025 bins of the 2048-point FFT: reference level in dB, applied Smooth cut in dB with negative = boost, applied
        Space cut in dB, Space reduction present in the total cut in dB (ducking curve);
        Mix and Max Cut already included), the meta buffer (frames 0..3 = peak main L / R, sidechain
        L / R, linear) and the seconds since the last call. It fills referenceDb, smoothCutDb, spaceRestDb, duck, the
        hasSidechain flag (signal present) and the display offset displayGainDb. It returns true only if something visible changed.
 WHY    The view repaints only on change, and the drawn cut must be the cut the engine applies. No allocation per call
        (many instances).
 AUTO GAIN  displayGainDb = one display offset in dB used by all drawing. Auto mode: target clamp(-12 - peak, 0, 40), peak
        follower 1.5 s, offset smoothing 0.8 s; while the input is below -90 dB or its peak is
        not finite, the offset holds.
*/

"use strict";

var BINS = 1025;            // bins 0..1024 of the engine's 2048-point FFT
var META_MAIN_L = 0, META_MAIN_R = 1, META_SC_L = 2, META_SC_R = 3;   // meta buffer frames of the peaks
var EPS_DB = 0.05;          // smaller changes are not visible (below 0.1 px)
var GATE_DB = -90;          // input peak below this = silence, the display gain holds
var SC_SIGNAL_MIN_LIN = 1e-4;   // sidechain peak above this (-80 dB) = signal present

// create(): a new reader with zeroed arrays
function create() {
    var peakDb = 0, haveGain = false, drawnOff = null;
    var r = {
        valid: false, displayGainDb: 0, hasSidechain: false,
        referenceDb: new Float64Array(BINS), smoothCutDb: new Float64Array(BINS), spaceRestDb: new Float64Array(BINS), duck: new Float64Array(BINS)
    };
    var stored = [r.referenceDb, r.smoothCutDb, r.spaceRestDb, r.duck];

    // updateGain(peak, dt): advance the automatic display offset
    function updateGain(peak, dt) {
        if (!(peak > 0) || !isFinite(peak)) return;
        var db = 20 * Math.log(peak) / Math.LN10;
        if (db < GATE_DB) return;
        if (!haveGain) {
            peakDb = db;
            r.displayGainDb = Math.max(0, Math.min(40, -12 - db));
            haveGain = true;
            return;
        }
        peakDb += (db - peakDb) * (1 - Math.exp(-dt / 1.5));
        r.displayGainDb += (Math.max(0, Math.min(40, -12 - peakDb)) - r.displayGainDb) * (1 - Math.exp(-dt / 0.8));
    }

    // differs(disp): a bin changed visibly
    function differs(disp) {
        for (var c = 0; c < stored.length; c++) {
            var a = disp[c], b = stored[c];
            for (var k = 0; k < BINS; k++) if (Math.abs(a[k] - b[k]) > EPS_DB) return true;
        }
        return false;
    }

    // update(disp, meta, dt): take one peek of the buffers; true = repaint needed
    r.update = function (disp, meta, dt) {
        if (!disp || disp.length < stored.length) return false;
        for (var i = 0; i < stored.length; i++) if (disp[i].length < BINS) return false;
        var changed = !r.valid || differs(disp);
        if (meta && meta.length > META_SC_R) {
            updateGain(Math.max(meta[META_MAIN_L], meta[META_MAIN_R]), dt);
            var sc = Math.max(meta[META_SC_L], meta[META_SC_R]) > SC_SIGNAL_MIN_LIN;
            if (sc !== r.hasSidechain) { r.hasSidechain = sc; changed = true; }
        }
        if (drawnOff === null || Math.abs(r.displayGainDb - drawnOff) > EPS_DB) changed = true;
        if (changed) {
            for (var c = 0; c < stored.length; c++) for (var k = 0; k < BINS; k++) stored[c][k] = disp[c][k];
            drawnOff = r.displayGainDb;
            r.valid = true;
        }
        return changed;
    };

    return r;
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
