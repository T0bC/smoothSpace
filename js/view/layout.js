/*
 layout.js  --  pure layout maps of the spectrum display (design size 360 x 133)

 WHAT   Frequency <-> x (log 20 Hz..20 kHz, 8 px padding), level dB <-> y (-4 dB at y 6, -70 dB at H - 16, shifted
        by the display offset), node weight / amount <-> y (centre H / 2, amplitude H / 2 - 10), handle and range
        line positions, the 60 colour stops of the hue gradient and the short value texts.
 WHY    Drawing and mouse editing must agree on every position, so the maps live here without any Max globals.
*/

"use strict";

var F_MIN = 20, F_MAX = 20000, PAD = 8, BANDS = 60;
var NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

// xOfHz(f, W): x pixel of frequency f
function xOfHz(f, W) { return PAD + Math.log(f / F_MIN) / Math.log(F_MAX / F_MIN) * (W - 2 * PAD); }

// hzOfX(x, W): inverse of xOfHz
function hzOfX(x, W) { return F_MIN * Math.pow(F_MAX / F_MIN, (x - PAD) / (W - 2 * PAD)); }

// pxPerDb(H): vertical scale of levels and cut depths
function pxPerDb(H) { return (H - 22) / 66; }

// yOfDb(db, H, off): y pixel of a level, off = display offset in dB
function yOfDb(db, H, off) { return 6 + (H - 22) * (-(db + off) - 4) / 66; }

// dbOfY(y, H, off): inverse of yOfDb
function dbOfY(y, H, off) { return -4 - (y - 6) * 66 / (H - 22) - off; }

// weightAmp(H): pixels of 100 % node amount
function weightAmp(H) { return H / 2 - 10; }

// yOfAmount(a, H): y of an amount -1..1
function yOfAmount(a, H) { return H / 2 - a * weightAmp(H); }

// amountOfY(y, H): inverse of yOfAmount
function amountOfY(y, H) { return (H / 2 - y) / weightAmp(H); }

// yOfWeight(w, H): y of a band weight 0..2 (1 = neutral, centre line)
function yOfWeight(w, H) { return yOfAmount(w - 1, H); }

// handlePos(node, W, H): centre of a node handle
function handlePos(node, W, H) { return { x: xOfHz(node.freq, W), y: yOfAmount(node.amt, H) }; }

// rangeX(hz, W): x of a range line
function rangeX(hz, W) { return xOfHz(hz, W); }

// bandHz(i): frequency of colour stop i of the hue gradient (BANDS stops, log spaced)
function bandHz(i) { return F_MIN * Math.pow(F_MAX / F_MIN, (i + 0.5) / BANDS); }

// bandAtX(x, W): index of the colour stop nearest to pixel x
function bandAtX(x, W) {
    var u = Math.log(hzOfX(x, W) / F_MIN) / Math.log(F_MAX / F_MIN) * BANDS - 0.5;
    return Math.max(0, Math.min(BANDS - 1, Math.round(u)));
}

// noteName(f): nearest note, C3 = MIDI note 60 (Live's naming)
function noteName(f) {
    var midi = Math.round(69 + 12 * Math.log(f / 440) / Math.LN2);
    return NOTES[((midi % 12) + 12) % 12] + (Math.floor(midi / 12) - 2);
}

// fmtShort(f): range line label: "80 Hz", "9.0 k", "12 k"
function fmtShort(f) {
    if (f < 999.5) return Math.round(f) + " Hz";
    return (f < 9950 ? (f / 1000).toFixed(1) : String(Math.round(f / 1000))) + " k";
}

if (typeof module !== "undefined") {
    module.exports = {
        F_MIN: F_MIN, F_MAX: F_MAX, PAD: PAD, BANDS: BANDS, xOfHz: xOfHz, hzOfX: hzOfX, pxPerDb: pxPerDb, yOfDb: yOfDb, dbOfY: dbOfY,
        weightAmp: weightAmp, yOfAmount: yOfAmount, amountOfY: amountOfY, yOfWeight: yOfWeight, handlePos: handlePos, rangeX: rangeX,
        bandHz: bandHz, bandAtX: bandAtX, noteName: noteName, fmtShort: fmtShort
    };
}
