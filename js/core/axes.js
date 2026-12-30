/*
 axes.js  --  frequency readout text

 WHAT   fmtHz: a frequency with its unit.
 WHY    A pure function (no Max globals) so one unit test (test/axes_test.js) pins the text the view shows.
 API    module.exports = { fmtHz }
*/

"use strict";

// fmtHz(f): readout text with unit: "45.3 Hz", "440 Hz", "1.00 kHz", "12.35 kHz".
function fmtHz(f) {
    if (f >= 999.5) return (f / 1000).toFixed(2) + " kHz";
    return (f < 99.95 ? f.toFixed(1) : String(Math.round(f))) + " Hz";
}

if (typeof module !== "undefined") {
    module.exports = { fmtHz: fmtHz };
}
