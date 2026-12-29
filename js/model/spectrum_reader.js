/*
 spectrum_reader.js  --  turns the engine's display buffer into the arrays the view draws

 WHAT   create() returns a reader; update(disp, meta, dt) takes the four channels peeked from the display buffer
        (1025 bins of the 2048-point FFT: reference level in dB, applied Smooth cut in dB with negative = boost, applied
        Space cut in dB, Space reduction present in the total cut in dB (ducking curve);
        Mix and Max Cut already included), the meta buffer (frames 0..3 = peak main L / R, sidechain
        L / R, linear) and the seconds since the last call. It fills S, sm, sp, duck, the sidechain flag (signal present) and
        the display offset off. It returns true only if something visible changed.
 WHY    The view repaints only on change, and the drawn cut must be the cut the engine applies. No allocation per call
        (many instances).
 AUTO GAIN  off = one display offset in dB used by all drawing. Auto mode: target clamp(-12 - peak, 0, 40), peak
        follower 1.5 s, offset smoothing 0.8 s; while the input is below -90 dB or its peak is
        not finite, the offset holds. setOffset(db)
        replaces the automatic value by a fixed one (null = automatic again).
*/

"use strict";

var BINS = 1025;            // bins 0..1024 of the engine's 2048-point FFT
var EPS_DB = 0.05;          // smaller changes are not visible (below 0.1 px)
var GATE_DB = -90;          // input peak below this = silence, the display gain holds
var SC_MIN = 1e-4;          // sidechain peak above this (-80 dB) = signal present

// create(): a new reader with zeroed arrays
function create() {
    var peakDb = 0, haveGain = false, drawnOff = null, manual = null;
    var r = {
        valid: false, off: 0, sidechain: false,
        S: new Float64Array(BINS), sm: new Float64Array(BINS), sp: new Float64Array(BINS), duck: new Float64Array(BINS)
    };
    var mine = [r.S, r.sm, r.sp, r.duck];

    // updateGain(peak, dt): advance the automatic display offset
    function updateGain(peak, dt) {
        if (manual !== null) { r.off = manual; return; }
        if (!(peak > 0) || !isFinite(peak)) return;
        var db = 20 * Math.log(peak) / Math.LN10;
        if (db < GATE_DB) return;
        if (!haveGain) {
            peakDb = db;
            r.off = Math.max(0, Math.min(40, -12 - db));
            haveGain = true;
            return;
        }
        peakDb += (db - peakDb) * (1 - Math.exp(-dt / 1.5));
        r.off += (Math.max(0, Math.min(40, -12 - peakDb)) - r.off) * (1 - Math.exp(-dt / 0.8));
    }

    // differs(disp): a bin changed visibly
    function differs(disp) {
        for (var c = 0; c < mine.length; c++) {
            var a = disp[c], b = mine[c];
            for (var k = 0; k < BINS; k++) if (Math.abs(a[k] - b[k]) > EPS_DB) return true;
        }
        return false;
    }

    // update(disp, meta, dt): take one peek of the buffers; true = repaint needed
    r.update = function (disp, meta, dt) {
        if (!disp || disp.length < mine.length) return false;
        for (var i = 0; i < mine.length; i++) if (disp[i].length < BINS) return false;
        var changed = !r.valid || differs(disp);
        if (meta && meta.length >= 4) {
            updateGain(Math.max(meta[0], meta[1]), dt);
            var sc = Math.max(meta[2], meta[3]) > SC_MIN;
            if (sc !== r.sidechain) { r.sidechain = sc; changed = true; }
        }
        if (drawnOff === null || Math.abs(r.off - drawnOff) > EPS_DB) changed = true;
        if (changed) {
            for (var c = 0; c < mine.length; c++) for (var k = 0; k < BINS; k++) mine[c][k] = disp[c][k];
            drawnOff = r.off;
            r.valid = true;
        }
        return changed;
    };

    // setOffset(db): fixed display offset in dB, null = automatic
    r.setOffset = function (db) {
        manual = db;
        if (db !== null) r.off = db;
        else haveGain = false;
        drawnOff = null;
    };
    r.isAuto = function () { return manual === null; };

    return r;
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
