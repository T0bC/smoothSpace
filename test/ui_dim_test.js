// ui_dim_test.js - jsc test for ui_dim.js
// What: checks the dim rules (device off dims every listed control; a node's dials and type menu dim while that node is
//       Off), the state intake from the parameter stream, that nothing is sent before all colours are known, that only
//       changed controls are sent and that a theme change resends everything.
// Why:  the js only runs inside Max; the rules decide which controls look disabled. Add a truth-table row here
//       for every rule you add in ui_dim.js.
// Run:  jsc test/ui_dim_test.js -- <project root>   (tools/run_tests.py does this). Prints "UI DIM TEST OK".

var DEBUG_ON = false;
var autowatch, inlets, outlets, inlet = 0, messagename = "";
var ROOT = arguments[0] || ".";
var outs = [];
function outlet() { outs.push(Array.prototype.slice.call(arguments)); }
function post() {}
load(ROOT + "/ui_dim.js");

function assert(c, m) { if (!c) throw new Error("FAIL: " + m); }
function eq(a, b, m) { assert(JSON.stringify(a) === JSON.stringify(b), m + ": " + JSON.stringify(a) + " != " + JSON.stringify(b)); }
function param(name, v) { inlet = 0; messagename = name; anything(v); }
function device(v) { inlet = 1; msg_int(v); }
function sends() { return outs.filter(function (o) { return o[0] === 1; }); }
function names() { var n = {}; sends().forEach(function (o) { n[o[3]] = true; }); return Object.keys(n).sort(); }
function deliver(shade) { TOKENS.forEach(function (t, i) { inlet = COLOR_INLET; messagename = t; anything(shade, i, 0, 1); }); }
// colour token a control's attribute was last sent with (decoded from the fake colour's green channel)
function tokenOf(name, attr) {
    var m = sends().filter(function (o) { return o[3] === name && o[4] === attr; });
    return m.length ? TOKENS[m[m.length - 1][6]] : null;
}

var GLOBALS = ["smoothAmt", "spreadOct", "focusAmt", "attackMs", "releaseMs", "spaceAmt", "spaceAttackMs",
    "spaceReleaseMs", "spaceFocusAmt", "maxCutDb", "maxBoostDb", "mixAmt", "outGainDb"];
var SPACE = ["lblSpAtk", "lblSpFocus", "lblSpRel", "lblSpace", "spaceAmt", "spaceAttackMs", "spaceFocusAmt", "spaceReleaseMs"];
var DIAL_LABELS = ["lblAmt", "lblFreq", "lblQ"];
var ALL = GLOBALS.concat(["deltaOn", "analyzeOn", "lblSpace", "lblSpAtk", "lblSpRel", "lblSpFocus"], DIAL_LABELS);
for (var n = 1; n <= 6; n++) ALL = ALL.concat(["n" + n + "On", "n" + n + "Type", "n" + n + "Freq", "n" + n + "Amt", "n" + n + "Q"]);
function nodeControls(n) { return ["n" + n + "Amt", "n" + n + "Freq", "n" + n + "Q", "n" + n + "Type"]; }
function dimmedNames() {
    var d = dimRules(st);
    return Object.keys(d).filter(function (k) { return d[k]; }).sort();
}

eq([inlets, outlets, COLOR_INLET], [3, 2, 2], "inlets / outlets");
eq(Object.keys(dimRules(st)).sort(), ALL.slice().sort(), "controls in the rule table");

// initial state = the parameter defaults: nodes 1 and 6 on, 2..5 off
var off = [];
[2, 3, 4, 5].forEach(function (i) { off = off.concat(nodeControls(i)); });
eq(dimmedNames(), off.concat(SPACE).sort(), "default: nodes 2..5 and the Space controls (no sidechain) dimmed");

// before colours nothing is sent
param("n2On", 1); param("n2On", 0);
assert(sends().length === 0, "nothing before colours");
inlet = COLOR_INLET; bang();
assert(outs.length === TOKENS.length && outs.every(function (o) { return o[0] === 0; }), "one token request each");
outs = [];
deliver(0.5);
eq(names(), ALL.slice().sort(), "all controls sent once colours are known");
assert(tokenOf("n2Freq", "activedialcolor") === "live_value_arc_zombie", "off node dial uses the zombie arc");
assert(tokenOf("n1Freq", "activedialcolor") === "live_value_arc", "on node dial uses the normal arc");
assert(tokenOf("n2On", "activebgoncolor") === "live_control_selection", "the On switch of an off node stays normal");

// Space controls follow the sidechain source: dimmed at 0, normal at 1, text and labels included
assert(tokenOf("spaceAmt", "activeslidercolor") === "live_value_arc_zombie" && tokenOf("spaceAttackMs", "textcolor") === "live_control_zombie", "no sidechain: Space dimmed");
assert(["lblSpace", "lblSpAtk", "lblSpRel", "lblSpFocus"].every(function (n) { return tokenOf(n, "textcolor") === "live_control_zombie"; }), "no sidechain: Space, Attack and Release labels dimmed");
assert(tokenOf("releaseMs", "textcolor") === null, "other numbox text is never recoloured");
outs = [];
param("scOn", 1);
eq(names(), SPACE, "sidechain chosen: only the Space controls resent");
assert(tokenOf("spaceAttackMs", "textcolor") === "live_control_fg" && tokenOf("spaceAmt", "activeslidercolor") === "live_value_bar", "Space normal");
assert(tokenOf("lblSpace", "textcolor") === "live_control_fg", "Space label normal");
outs = [];
param("scOn", 0);
eq(names(), SPACE, "sidechain removed: dimmed again");
param("scOn", 1);

// the knob labels follow the selected node's switch
outs = [];
param("selNode", 2);
eq(names(), DIAL_LABELS, "node 2 is off: only the knob labels dim");
assert(tokenOf("lblFreq", "textcolor") === "live_control_zombie", "label dim");
outs = [];
param("selNode", 1);
assert(tokenOf("lblQ", "textcolor") === "live_control_fg", "node 1 is on: label normal");

// node switch dims exactly that node; other names on the stream are ignored
outs = [];
param("n1On", 0);
eq(names(), nodeControls(1).concat(DIAL_LABELS).sort(), "n1 off (selected): node 1 and the knob labels resent");
assert(tokenOf("n1Q", "textcolor") === "live_control_zombie", "dim text");
outs = [];
param("n1On", 0); param("smoothAmt", 0.3); param("n3Freq", 900);
assert(sends().length === 0, "unchanged / irrelevant: no output");
param("n3On", 1);
eq(names(), nodeControls(3), "n3 on: only node 3 resent");
assert(tokenOf("n3Amt", "activedialcolor") === "live_value_arc", "normal again");

// device off dims everything, device on restores the node rules
outs = [];
device(0);
assert(dimmedNames().length === ALL.length, "device off: all dimmed");
assert(tokenOf("smoothAmt", "activeslidercolor") === "live_value_arc_zombie", "numbox zombie bar");
assert(tokenOf("deltaOn", "activebgoncolor") === "live_control_zombie", "toggle zombie");
outs = [];
device(1);
assert(tokenOf("smoothAmt", "activeslidercolor") === "live_value_bar", "numbox back");
assert(tokenOf("n1Freq", "activedialcolor") === null, "node 1 is off: stays dimmed, not resent");

// theme change resends everything, nothing while colours are incomplete
outs = []; inlet = COLOR_INLET; bang();
outs = [];
param("n1On", 1); assert(sends().length === 0, "no output while colours incomplete");
deliver(0.25);
eq(names(), ALL.slice().sort(), "all resent after theme change");
assert(sends()[0][5] === 0.25, "new colours used");
print("UI DIM TEST OK");
