// axes_test.js - jsc test for js/core/axes.js (frequency readout text)
// What: the unit and the number of decimals of fmtHz in each range.
// Why:  the pointer readout of the display shows this text.
// Run:  jsc test/axes_test.js -- <project root>   (tools/run_tests.py does this). Prints "AXES TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var mod = { exports: {} };
(new Function("module", "exports", read(ROOT + "js/core/axes.js")))(mod, mod.exports);
var A = mod.exports, fails = [], nChecks = 0;
function check(c, msg) { nChecks++; if (!c) fails.push(msg); }
check(A.fmtHz(45.34) === "45.3 Hz" && A.fmtHz(440.2) === "440 Hz" && A.fmtHz(1000) === "1.00 kHz" && A.fmtHz(12345) === "12.35 kHz", "fmtHz");
if (fails.length) { print("AXES TEST FAILED: " + fails.join("; ")); quit(1); }
print("AXES TEST OK (" + nChecks + " checks)");
