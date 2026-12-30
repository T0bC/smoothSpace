// ui_dim_test.js - jsc test for ui_dim.js
// What: checks the dim rules (device off dims every listed control; a node's dials and type menu dim while that node is
//       Off), the state intake from the parameter stream, that nothing is sent before all colours are known, that only
//       changed controls are sent and that a theme change resends everything. The type menu backgrounds follow the
//       selected node only.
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
    "spaceReleaseMs", "spaceFocusAmt", "spaceWidthAmt", "maxCutDb", "maxBoostDb", "mixAmt", "outGainDb"];
var SPACE = ["lblSpAtk", "lblSpFocus", "lblSpRel", "lblSpWidth", "lblSpace", "spaceAmt", "spaceAttackMs", "spaceFocusAmt", "spaceReleaseMs", "spaceWidthAmt"];
var SPACE_BOXES = ["spaceAmt", "spaceAttackMs", "spaceReleaseMs", "spaceFocusAmt", "spaceWidthAmt"];
var DIAL_LABELS = ["lblAmt", "lblFreq", "lblQ"];
var ALL = GLOBALS.concat(["deltaOn", "lblSpace", "lblSpAtk", "lblSpRel", "lblSpFocus", "lblSpWidth"], DIAL_LABELS);
for (var n = 1; n <= 6; n++) ALL = ALL.concat(["n" + n + "Type", "n" + n + "Freq", "n" + n + "Amt", "n" + n + "Q"]);
function nodeControls(n) { return ["n" + n + "Amt", "n" + n + "Freq", "n" + n + "Q", "n" + n + "Type"]; }
function dimmedNames() {
    var d = dimRules(dimState);
    return Object.keys(d).filter(function (k) { return d[k]; }).sort();
}

eq([inlets, outlets, COLOR_INLET], [3, 2, 2], "inlets / outlets");
eq(Object.keys(dimRules(dimState)).sort(), ALL.slice().sort(), "controls in the rule table");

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

// Space controls follow the sidechain source: dimmed at 0, normal at 1, text and labels included
assert(SPACE_BOXES.every(function (n) { return tokenOf(n, "activeslidercolor") === "live_surface_bg" && tokenOf(n, "textcolor") === "live_control_fg_off_zombie"; }), "no sidechain: all five Space boxes dimmed alike");
assert(["lblSpace", "lblSpAtk", "lblSpRel", "lblSpFocus", "lblSpWidth"].every(function (n) { return tokenOf(n, "textcolor") === "live_control_zombie"; }), "no sidechain: Space, Attack and Release labels dimmed");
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
eq(names(), DIAL_LABELS.concat(["n1Type", "n2Type"]).sort(), "node 2 is off: knob labels dim, backgrounds of nodes 1 and 2 move");
eq(sends().filter(function (o) { return /Type$/.test(o[3]); }).map(function (o) { return o[3] + " " + o[4]; }),
    ["n1Type activebgcolor", "n2Type activebgcolor"], "only the two affected menu backgrounds");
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

// selected menu background = surface mixed 14 % towards white, the others = the control background
// theme(surface, control): a theme change delivering these two greys (other tokens black)
function theme(surface, control) {
    inlet = COLOR_INLET; bang(); outs = [];
    TOKENS.forEach(function (t) {
        var g = t === "live_surface_bg" ? surface : (t === "live_control_bg" ? control : 0);
        inlet = COLOR_INLET; messagename = t; anything(g, g, g, 1);
    });
}
// bg(n): the activebgcolor last sent to node n's menu, rounded
function bg(n) {
    var m = sends().filter(function (o) { return o[3] === "n" + n + "Type" && o[4] === "activebgcolor"; });
    return m.length ? m[m.length - 1].slice(5).map(function (v) { return Math.round(v * 1000) / 1000; }) : null;
}
function bgSends() { return sends().filter(function (o) { return o[4] === "activebgcolor"; }); }
[[0.2, 0.14, 0.312], [0.75, 0.9, 0.785]].forEach(function (t) {        // dark and light: surface, control, selected
    theme(t[0], t[1]);
    eq(bgSends().length, 6, "theme change: all six menus");
    eq(bg(1), [t[2], t[2], t[2], 1], "selected node 1, surface " + t[0]);
    for (var k = 2; k <= 6; k++) eq(bg(k), [t[1], t[1], t[1], 1], "not selected: " + k);
});
outs = []; device(0);
eq(bgSends().length, 0, "device off: backgrounds untouched");
theme(0.2, 0.14);
eq([bg(1), bg(2)], [[0.312, 0.312, 0.312, 1], [0.14, 0.14, 0.14, 1]], "device off: the selection stays");
outs = []; device(1); param("n2On", 0); param("n2On", 1); param("selNode", 1);
eq(bgSends().length, 0, "device on, node switches, same selection: no background");
assert(sends().every(function (o) { return !/bordercolor$/.test(o[4]); }), "borders are never set");

// theme change resends everything, nothing while colours are incomplete
outs = []; inlet = COLOR_INLET; bang();
outs = [];
param("n1On", 1); assert(sends().length === 0, "no output while colours incomplete");
deliver(0.25);
eq(names(), ALL.slice().sort(), "all resent after theme change");
assert(sends()[0][5] === 0.25, "new colours used");
// every colour of every control: the normal token when it works, a dimmed one when it does not
// wrong(dim): "control attribute" pairs whose last colour does not match; the Space bar dims to the surface colour
function wrong(dim) {
    return sends().filter(function (o) { return o[4] !== "activebgcolor"; }).filter(function (o) {
        var t = TOKENS[o[6]], dimmed = /zombie/.test(t) || t === "live_surface_bg";
        return dimmed !== dim;
    }).map(function (o) { return o[3] + " " + o[4]; });
}
// resend(): every control again, as after a theme change
function resend() { inlet = COLOR_INLET; bang(); outs = []; deliver(0.5); }
for (var i = 1; i <= 6; i++) param("n" + i + "On", 1);
resend();
eq(names(), ALL.slice().sort(), "all controls resent");
eq(wrong(false), [], "everything on: normal colours");
device(0); resend();
eq(wrong(true), [], "device off: dimmed colours");
device(1);
// node 6 dims like the others
outs = []; param("n6On", 0);
eq(names(), nodeControls(6), "n6 off: node 6 dims");
param("n6On", 1);
// the device state may arrive as a float; a number on another inlet is not the device state
outs = []; inlet = 1; msg_float(0);
assert(tokenOf("smoothAmt", "activeslidercolor") === "live_value_arc_zombie", "float 0 = device off");
inlet = 1; msg_float(1);
outs = []; inlet = 0; msg_int(0);
eq(names(), [], "int on inlet 0 does not switch the device off");
// dimmed Space box, both theme polarities: the value text stands out from the fill bar. Values = the Live theme
// colours in Max's live-dark / live-light theme files.
var THEMES = {
    dark: { live_surface_bg: 0x36, live_control_fg_off_zombie: 0x69, live_value_arc_zombie: 0x75, live_control_zombie: 0x75 },
    light: { live_surface_bg: 0xa5, live_control_fg_off_zombie: 0x6e, live_value_arc_zombie: 0xf1, live_control_zombie: 0xf1 }
};
// contrast(a, b): WCAG contrast ratio of two grey levels 0..255
function contrast(a, b) {
    var lum = function (v) { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return (Math.max(lum(a), lum(b)) + 0.05) / (Math.min(lum(a), lum(b)) + 0.05);
}
param("scOn", 0);
Object.keys(THEMES).forEach(function (theme) {
    inlet = COLOR_INLET; bang(); outs = [];
    TOKENS.forEach(function (t) {
        var g = (THEMES[theme][t] === undefined ? 0 : THEMES[theme][t]) / 255;
        inlet = COLOR_INLET; messagename = t; anything(g, g, g, 1);
    });
    SPACE_BOXES.forEach(function (n) {
        var rgb = function (attr) {
            return Math.round(255 * sends().filter(function (o) { return o[3] === n && o[4] === attr; })[0][5]);
        };
        var c = contrast(rgb("activeslidercolor"), rgb("textcolor"));
        assert(c >= 2, theme + " " + n + ": bar against value text " + c.toFixed(2));
    });
});
print("UI DIM TEST OK");
