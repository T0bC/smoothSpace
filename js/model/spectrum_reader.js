/*
 spectrum_reader.js  --  turns the published buffers into the arrays the view draws

 WHAT   create() returns a reader; update(spec, meta, p, dt, notch) takes the values peeked from the spec buffer (60 bands
        x 6 fields: L, S, r_smooth, r_space, Lsc, w) and the meta buffer (frames 0..3 = peak main L / R, sidechain
        L / R, linear), the parameter values p and the seconds since the last call. It fills L S Lsc w, the applied
        cut split into cs (Smooth cut) bs (boost) cp (Space cut), outDb (level after the cut), the largest cut and
        its band, the sidechain flag and the display offset off. It returns true only if something visible changed.
        The applied reduction is r = clamp(r_smooth + r_space, -Max Boost, Max Cut) * Mix, as the engine combines the
        two fields; the parts add up to r.
 NOTCHES notch = {idx, db}: the six tracking-notch slots (fractional band index, depth in dB, 0 = unused; Mix and
        Max Cut already included, Smooth only). Each depth is added to the Smooth cut of the nearest band, as the
        engine adds notch dB to the band reduction. Omitted = no notches.
 WHY    The view repaints only on change, and the drawn cut must be the cut the engine applies.
 AUTO GAIN  off = one display offset in dB used by all drawing. Auto mode: target clamp(-12 - peak, 0, 40), peak
        follower 1.5 s, offset smoothing 0.8 s; while the input is below -90 dB the offset holds. setOffset(db)
        replaces the automatic value by a fixed one (null = automatic again).
*/

"use strict";

var B = 60, FIELDS = 6;
var EPS_DB = 0.05;          // smaller changes are not visible (below 0.1 px)
var GATE_DB = -90;          // input peak below this = silence, the display gain holds
var SC_MIN = 1e-4;          // sidechain peak above this (-80 dB) = signal present

// create(): a new reader with zeroed arrays
function create() {
    var last = new Float64Array(B * FIELDS);
    var notchDb = new Float64Array(B), newNotch = new Float64Array(B);    // notch depth per band
    var lastKey = "";
    var peakDb = 0, haveGain = false, drawnOff = null, manual = null;
    var r = {
        valid: false, off: 0, sidechain: false, maxCut: 0, maxBand: 0, anyS: false, anyB: false, anyP: false,
        L: new Float64Array(B), S: new Float64Array(B), Lsc: new Float64Array(B), w: new Float64Array(B),
        cs: new Float64Array(B), bs: new Float64Array(B), cp: new Float64Array(B), outDb: new Float64Array(B)
    };

    // updateGain(peak, dt): advance the automatic display offset
    function updateGain(peak, dt) {
        if (manual !== null) { r.off = manual; return; }
        if (!(peak > 0)) return;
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

    // derive(p): split the applied reduction of every band into the drawn layers
    function derive(p) {
        var mix = p.mixAmt, hi = p.maxCutDb, lo = -p.maxBoostDb, i;
        r.maxCut = 0; r.maxBand = 0; r.anyS = false; r.anyB = false; r.anyP = false;
        for (i = 0; i < B; i++) {
            var o = i * FIELDS, rs = last[o + 2], rp = last[o + 3];
            r.L[i] = last[o]; r.S[i] = last[o + 1]; r.Lsc[i] = last[o + 4]; r.w[i] = last[o + 5];
            var total = Math.max(lo, Math.min(hi, rs + rp));
            var sm = Math.max(lo, Math.min(hi, rs));
            r.cs[i] = mix * Math.max(sm, 0);
            r.bs[i] = mix * Math.max(-sm, 0);
            r.cp[i] = mix * Math.max(total - sm, 0);
            r.cs[i] += notchDb[i];
            r.outDb[i] = r.L[i] - r.cs[i] + r.bs[i] - r.cp[i];
            if (r.cs[i] >= 0.05) r.anyS = true;
            if (r.bs[i] >= 0.05) r.anyB = true;
            if (r.cp[i] >= 0.05) r.anyP = true;
            if (r.cs[i] + r.cp[i] > r.maxCut) { r.maxCut = r.cs[i] + r.cp[i]; r.maxBand = i; }
        }
    }

    // gather(notch): depth per band from the notch slots into newNotch
    function gather(notch) {
        newNotch.fill(0);
        if (!notch) return;
        for (var k = 0; k < notch.db.length; k++) {
            if (!(notch.db[k] > 0)) continue;
            newNotch[Math.max(0, Math.min(B - 1, Math.round(notch.idx[k])))] += notch.db[k];
        }
    }

    // update(spec, meta, p, dt, notch): take one peek of the buffers; true = repaint needed
    r.update = function (spec, meta, p, dt, notch) {
        if (!spec || spec.length < B * FIELDS) return false;
        var changed = !r.valid, i;
        for (i = 0; i < B * FIELDS && !changed; i++) if (Math.abs(spec[i] - last[i]) > EPS_DB) changed = true;
        gather(notch);
        for (i = 0; i < B && !changed; i++) if (Math.abs(newNotch[i] - notchDb[i]) > EPS_DB) changed = true;
        if (meta && meta.length >= 4) {
            updateGain(Math.max(meta[0], meta[1]), dt);
            var sc = Math.max(meta[2], meta[3]) > SC_MIN && (p.spaceAmt > 0 || p.scAnalyse > 0);
            if (sc !== r.sidechain) { r.sidechain = sc; changed = true; }
        }
        var key = p.mixAmt + " " + p.maxCutDb + " " + p.maxBoostDb;
        if (key !== lastKey) { lastKey = key; changed = true; }
        if (drawnOff === null || Math.abs(r.off - drawnOff) > EPS_DB) changed = true;
        if (changed) {
            for (i = 0; i < B * FIELDS; i++) last[i] = spec[i];
            notchDb.set(newNotch);
            drawnOff = r.off;
            r.valid = true;
            derive(p);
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
