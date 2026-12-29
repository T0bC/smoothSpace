// view_layout_test.js - pure layout helpers js/view/layout.js (design size 360 x 125)
// What: expected pixel values hand-computed from the UI axes: x log 20 Hz..20 kHz with 8 px padding, level
//       y = 6 + (H - 22) * (-(dB + off) - 4) / 66, weight amplitude H/2 - 10, plus the inverse maps and note names.
// Why:  drawing and mouse editing share these maps.
// Run:  jsc test/view_layout_test.js -- <project root>. Prints "VIEW LAYOUT TEST OK".
var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var m = { exports: {} };
(new Function("module", "exports", read(ROOT + "js/view/layout.js")))(m, m.exports);
var L = m.exports;
var fails = [];
function eq(a, b, msg, tol) { if (!(Math.abs(a - b) <= (tol || 1e-9))) fails.push(msg + ": " + a + " != " + b); }
// 20 Hz -> 8, 20 kHz -> 352; one decade = 344 / 3 px
eq(L.xOfHz(20, 360), 8, "x 20"); eq(L.xOfHz(20000, 360), 352, "x 20k");
eq(L.xOfHz(200, 360), 8 + 344 / 3, "x 200");
eq(L.hzOfX(8 + 344 / 3 * 2, 360), 2000, "hz of x", 1e-6);
// H 125: -4 dB at y 6, -70 dB at y 6 + 103 = 109
eq(L.yOfDb(-4, 125, 0), 6, "y -4"); eq(L.yOfDb(-70, 125, 0), 109, "y -70");
eq(L.yOfDb(-22, 125, 18), 6, "offset lifts by 18 dB");
eq(L.pxPerDb(125), 103 / 66, "px per dB");
eq(L.dbOfY(109, 125, 10), -80, "db of y", 1e-9);
// weight: centre 62.5, amp 52.5
eq(L.yOfAmount(1, 125), 10, "y +100 %"); eq(L.yOfAmount(-1, 125), 115, "y -100 %"); eq(L.yOfWeight(1, 125), 62.5, "neutral");
eq(L.amountOfY(36.25, 125), 0.5, "amount of y");
var h = L.handlePos({ freq: 200, amt: -0.5 }, 360, 125);
eq(h.x, 8 + 344 / 3, "handle x"); eq(h.y, 88.75, "handle y");
eq(L.rangeX(2000, 360), 8 + 344 * 2 / 3, "range x");
// colour stop i = 20 * 1000^((i + 0.5) / 60); bandAtX picks the nearest stop
eq(L.bandHz(0), 20 * Math.pow(1000, 0.5 / 60), "band 0"); eq(L.bandHz(59), 20 * Math.pow(1000, 59.5 / 60), "band 59");
eq(L.bandAtX(0, 360), 0, "band left"); eq(L.bandAtX(360, 360), 59, "band right");
eq(L.bandAtX(L.xOfHz(L.bandHz(31), 360) + 1, 360), 31, "band mid");
// note names, C3 = MIDI 60 (261.63 Hz), A3 = 440 Hz
if (L.noteName(440) !== "A3" || L.noteName(261.63) !== "C3" || L.noteName(27.5) !== "A-1") fails.push("notes " + [L.noteName(440), L.noteName(261.63), L.noteName(27.5)]);
if (L.fmtShort(80) !== "80 Hz" || L.fmtShort(9000) !== "9.0 k" || L.fmtShort(12000) !== "12 k") fails.push("range text " + [L.fmtShort(80), L.fmtShort(9000), L.fmtShort(12000)]);
if (fails.length) { print("VIEW LAYOUT TEST FAILED: " + fails.join("; ")); quit(1); }
print("VIEW LAYOUT TEST OK");
