// edit_test.js - jsc test for js/view/edit.js (pure mouse / keyboard editing logic of the display)
// What: hit test priorities, handle and range drags, double-click actions, keyboard steps and the Info View texts.
// Why:  the editing rules are checked here with positions computed by hand from the axis definitions.
// Run:  jsc test/edit_test.js -- <project root>   (tools/run_tests.py does this). Prints "EDIT TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
// load(path): a CommonJS module from the device folder
function mod(path) { var m = { exports: {} }; (new Function("module", "exports", read(ROOT + path)))(m, m.exports); return m.exports; }
var layout = mod("js/view/layout.js"), edit = mod("js/view/edit.js");

var fails = [], n = 0;
function check(c, msg) { n++; if (!c) fails.push(msg); }
function near(a, b, tol) { return Math.abs(a - b) <= (tol === undefined ? 1e-6 : tol); }
var W = 360, H = 125;
var lx = function (f) { return 8 + Math.log(f / 20) / Math.log(1000) * 344; };   // axis: 20 Hz..20 kHz, 8 px padding
var ay = function (a) { return 62.5 - a * 52.5; };                               // centre 62.5, amplitude 52.5
var icon = function (x, y) { return Math.abs(x - 352) <= 7 && Math.abs(y - 117) <= 7; };
var chip = function (x, y) { return x >= 24 && x <= 80 && y >= 12 && y <= 22; };
var OPT = { icon: icon, chip: chip };

// params(over): all nodes off, full range, plus the overrides
function params(over) {
    var p = { rangeLoHz: 20, rangeHiHz: 20000 }, k;
    for (var i = 1; i <= 6; i++) { p["n" + i + "On"] = 0; p["n" + i + "Type"] = 1; p["n" + i + "Freq"] = 1000; p["n" + i + "Amt"] = 0; p["n" + i + "Width"] = 1; }
    for (k in over) p[k] = over[k];
    return p;
}
// str(msgs): messages as one comparable string, numbers to 2 decimals
function str(msgs) { return msgs.map(function (m) { return m[0] + " " + Math.round(m[1] * 100) / 100; }).join("|"); }
var two = { n1On: 1, n1Freq: 200, n1Amt: 0.5, n3On: 1, n3Freq: 210, n3Amt: 0.5 };

// ---- hit test
var e = edit.create(layout), p = params(two);
var h = e.hit(lx(200) + 8.9, ay(0.5), W, H, params({ n1On: 1, n1Freq: 200, n1Amt: 0.5 }), 2, OPT);
check(h.kind === "handle" && h.node === 1, "handle radius 9: " + JSON.stringify(h));
check(e.hit(lx(200) + 9.1, ay(0.5), W, H, params({ n1On: 1, n1Freq: 200, n1Amt: 0.5 }), 2, OPT).kind === "empty", "outside radius 9");
check(e.hit(lx(200), ay(0.5), W, H, params({ n1Freq: 200, n1Amt: 0.5 }), 1, OPT).kind === "empty", "Off nodes have no handle");
check(e.hit(lx(200), ay(0.5), W, H, p, 3, OPT).node === 3, "selected handle wins though farther");
check(e.hit(lx(200), ay(0.5), W, H, p, 2, OPT).node === 1, "else nearest");
check(e.hit(lx(210), ay(0.5), W, H, p, 2, OPT).node === 3, "nearest is node 3 at its own centre");
var r = params({ rangeLoHz: 100, rangeHiHz: 5000 });
var hl = e.hit(lx(100) + 3.9, 80, W, H, r, 1, OPT), hh = e.hit(lx(5000) - 3.9, 80, W, H, r, 1, OPT);
check(hl.kind === "range" && hl.which === "lo" && hh.kind === "range" && hh.which === "hi", "range lines within 4 px");
check(e.hit(lx(100) + 4.1, 80, W, H, r, 1, OPT).kind === "empty", "range line 4.1 px away");
check(e.hit(lx(100), ay(0), W, H, params({ rangeLoHz: 100, n1On: 1, n1Freq: 100 }), 1, OPT).kind === "handle", "handle wins over range line");
check(e.hit(352, 117, W, H, params({}), 1, OPT).kind === "icon", "icon wins over the Range High line under it");
check(e.hit(lx(20000), ay(-1), W, H, params({ n1On: 1, n1Freq: 20000, n1Amt: -1 }), 1, OPT).kind === "handle", "handle wins over icon");
check(e.hit(40, 17, W, H, params({}), 1, OPT).kind === "chip", "chip");

// ---- handle press / drag
e = edit.create(layout); p = params(two);
var x0 = lx(200) - 3, y0 = ay(0.5) - 2;
check(str(e.press(x0, y0, W, H, p, 2, OPT, false)) === "selNode 1", "press selects (nearest)");
check(str(e.drag(x0, y0, W, H, p)) === "", "no movement: handle does not jump, nothing sent");
var msgs = e.drag(x0 + lx(400) - lx(200), y0, W, H, p);
check(msgs.length === 1 && msgs[0][0] === "n1Freq" && near(msgs[0][1], 400, 0.02), "horizontal drag, grab offset kept: " + str(msgs));
check(str(e.drag(x0 + lx(400) - lx(200), y0, W, H, p)) === "", "same pointer again: nothing sent");
msgs = e.drag(x0 + lx(400) - lx(200), y0 + 10.5, W, H, p);     // 10.5 px = 20 %
check(str(msgs) === "n1Amt 0.3", "vertical drag sends amount only: " + str(msgs));
msgs = e.drag(x0 + lx(400) - lx(200), y0 + 10.5 - 0.7, W, H, p);   // 0.7 px = 1.33 % -> 31 %
check(str(msgs) === "n1Amt 0.31", "1 % steps: " + str(msgs));
msgs = e.drag(9000, -9000, W, H, p);
check(str(msgs) === "n1Freq 20000|n1Amt 1", "clamped high: " + str(msgs));
msgs = e.drag(-9000, 9000, W, H, p);
check(str(msgs) === "n1Freq 20|n1Amt -1", "clamped low: " + str(msgs));
check(e.dragging() === true, "dragging");
e.release();
check(e.dragging() === false && str(e.drag(100, 50, W, H, p)) === "", "release ends the drag");

// an amount between two 1 % steps (automation) is not rewritten by a horizontal drag
e = edit.create(layout); p = params({ n1On: 1, n1Freq: 200, n1Amt: 0.503 });
e.press(lx(200), ay(0.503), W, H, p, 1, OPT, false);
msgs = e.drag(lx(400), ay(0.503), W, H, p);
check(msgs.length === 1 && msgs[0][0] === "n1Freq", "untouched axis keeps its value: " + str(msgs));

// ---- alt-click, double-click on a handle
p = params(two); e = edit.create(layout);
check(str(e.press(lx(210), ay(0.5), W, H, p, 3, OPT, true)) === "n3On 0" && e.dragging() === false, "alt-click turns Off, no drag");
check(str(e.press(lx(210), ay(0.5), W, H, p, 3, OPT, false)) === "", "press on the selected handle sends nothing");
check(str(e.dblclick(lx(210), ay(0.5), W, H, p, 3, OPT, false)) === "n3On 0" && e.dragging() === false, "double-click turns Off");
check(str(e.dblclick(lx(5000), 30, W, H, p, 3, OPT, true)) === "", "double-click with Alt never creates (second Alt-click on a vanished handle)");

// ---- range line
e = edit.create(layout); p = params({ rangeLoHz: 100, rangeHiHz: 5000 });
check(str(e.press(lx(100) + 2, 80, W, H, p, 1, OPT, false)) === "", "range press sends nothing");
msgs = e.drag(lx(300) + 2, 20, W, H, p);
check(msgs.length === 1 && msgs[0][0] === "rangeLoHz" && near(msgs[0][1], 300, 0.02), "Range Low drag, log, offset kept: " + str(msgs));
msgs = e.drag(9000, 80, W, H, p);
check(msgs.length === 1 && near(msgs[0][1], 5000 / Math.pow(2, 1 / 6), 0.02), "Low stops 1/6 oct under High: " + str(msgs));
msgs = e.drag(-9000, 80, W, H, p);
check(str(msgs) === "rangeLoHz 20", "Low clamped at 20");
e.release(); e.press(lx(5000), 80, W, H, p, 1, OPT, false);
msgs = e.drag(-9000, 80, W, H, p);
check(msgs.length === 1 && msgs[0][0] === "rangeHiHz" && near(msgs[0][1], 100 * Math.pow(2, 1 / 6), 0.02), "High stops 1/6 oct over Low: " + str(msgs));
check(str(e.drag(9000, 80, W, H, p)) === "rangeHiHz 20000", "High clamped at 20000");
e.release();
check(str(e.dblclick(lx(100), 80, W, H, p, 1, OPT, false)) === "rangeLoHz 20", "double-click resets Low");
check(str(e.dblclick(lx(5000), 80, W, H, p, 1, OPT, false)) === "rangeHiHz 20000", "double-click resets High");
check(str(e.dblclick(lx(20), 80, W, H, params({}), 1, OPT, false)) === "", "reset of a line already there sends nothing");

// ---- empty display
e = edit.create(layout); p = params({ n1On: 1, n1Freq: 60, n2Type: 2 });
check(str(e.press(lx(1000), ay(0.4), W, H, p, 1, OPT, false)) === "" && !e.dragging(), "single click on empty: nothing");
msgs = e.dblclick(lx(1000), ay(0.4), W, H, p, 1, OPT, false);
check(str(msgs) === "n2Freq 1000|n2Amt 0.4|n2Width 1.2|n2On 1|selNode 2", "shelf node 2 on, width 1.2: " + str(msgs));
msgs = e.dblclick(lx(3000), ay(-0.25), W, H, params({ n1On: 1, n2On: 1 }), 2, OPT, false);
check(str(msgs) === "n3Freq 3000|n3Amt -0.25|n3Width 1|n3On 1|selNode 3", "bell node 3, width 1: " + str(msgs));
check(!e.dragging(), "no drag after creating");
var full = params({ n1On: 1, n2On: 1, n3On: 1, n4On: 1, n5On: 1, n6On: 1 });
check(str(e.dblclick(lx(3000), ay(-0.25), W, H, full, 1, OPT, false)) === "", "no free node: nothing");
check(str(e.dblclick(352, 117, W, H, p, 1, OPT, false)) === "" && str(e.dblclick(40, 17, W, H, p, 1, OPT, false)) === "", "icon and chip are not empty display");

// ---- keyboard
p = params({ n2On: 1, n2Freq: 1000, n2Amt: 0.5 });
check(near(e.key("left", false, p, 2)[0][1], 1000 / Math.pow(2, 1 / 12), 0.02), "left 1/12 oct");
check(near(e.key("right", true, p, 2)[0][1], 1000 * Math.pow(2, 1 / 3), 0.02), "shift right 1/3 oct");
check(str(e.key("up", false, p, 2)) === "n2Amt 0.55" && str(e.key("down", false, p, 2)) === "n2Amt 0.45", "amount 5 %");
check(str(e.key("delete", false, p, 2)) === "n2On 0", "delete = Off");
check(str(e.key("up", false, params({ n2On: 1, n2Amt: 1 }), 2)) === "", "at the limit: nothing");
check(str(e.key("left", false, params({ n2On: 1, n2Freq: 20 }), 2)) === "", "freq limit: nothing");
check(str(e.key("delete", false, p, 3)) === "" && str(e.key("up", false, p, 3)) === "", "Off node: nothing");
// Max key codes: arrows 28..31, backspace 8, delete 127
check([28, 29, 30, 31, 8, 127].map(function (c) { return edit.keyName(c, 0); }).join() === "left,right,up,down,delete,delete", "key codes");
check(edit.keyName(0, 29) === "right" && edit.keyName(97, 97) === null, "text character fallback, other keys ignored");

// ---- Info View texts
var t = function (hit, over) { return edit.describe(hit, params(over || {})); };
var texts = [t({ kind: "handle", node: 2 }, { n2Type: 2 }), t({ kind: "range", which: "lo" }), t({ kind: "range", which: "hi" }), t({ kind: "chip" }), t({ kind: "icon" }), t({ kind: "empty" })];
check(/^Node 2 \(high shelf\)/.test(texts[0]) && /Alt-click/.test(texts[0]), "handle text: " + texts[0]);
check(/^Range Low/.test(texts[1]) && /^Range High/.test(texts[2]), "range texts");
check(/gain/i.test(texts[3]) && /project page/i.test(texts[4]) && /Double-click/.test(texts[5]), "chip / icon / empty texts");

if (fails.length) { print("EDIT TEST FAILED: " + fails.join("; ")); quit(1); }
print("EDIT TEST OK (" + n + " checks)");
