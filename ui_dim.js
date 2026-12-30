/*
 * ui_dim.js - classic `js` object: greys out controls that currently have no effect.
 *
 * What: keeps the few state values that decide whether a control matters (device on / off, the six node
 *       switches, the selected node and whether a sidechain source is chosen) and gives every affected control the theme's "zombie" colours (or the normal ones). The
 *       controls stay fully editable (no `active 0`). Also marks the selected node: its filter shape menu gets the
 *       lighter grey background (activebgcolor) of the selected node cell, the other menus the control background.
 *       This depends on the selected node only, not on device or node switches.
 * Why:  one place holds the dim rules; colours always come from the Live theme via live.colors,
 *       so the look follows theme changes.
 * Inlets: 0 the parameter stream `<name> <value>` plus `selNode <n>` and `scOn <0|1>` (node switches
 *         n1On .. n6On, the selected node and the sidechain state are used, everything else is ignored), 1 device on (1) / off (0), 2 live.colors output (`<token> r g b a`) and bang = (re)request
 *         colours.
 * Outlet 0: colour token names for live.colors (one message per token).
 * Outlet 1: `script sendbox <varname> <attr> r g b a` for thispatcher. Only changed controls are sent,
 *       everything again after a theme change. Nothing is sent before all colours are known.
 * Console prefix "smoothSpace:". The rules (dimRules) are testable without Max (test/ui_dim_test.js).
 *
 * HOW TO ADD A RULE
 *   1. Give the box a scripting name (varname) in the patch.
 *   2. If the rule needs a new state value: add a key to `dimState` and store it in anything() (parameter stream) or
 *      msg_int (a new inlet; keep the colour inlet LAST and update COLOR_INLET).
 *   3. Add a row to CONTROLS with addControls([varname, ...], kind, function (s) { return <true when dimmed>; }).
 *      `kind` is a key of KINDS (dial, numbox, scNumbox, menu, text, label) = which colour attributes are switched.
 *      The device-off condition is added to every rule automatically.
 *      The selection background (markSelection) is not a dim rule and stays outside this table.
 *   4. Extend test/ui_dim_test.js with the new truth table rows.
 */

"use strict";
// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 3;
outlets = 2;
var self = this;   // the js object (strict mode: a plain function call has no `this`)

var DEBUG = (typeof DEBUG_ON !== "undefined") ? DEBUG_ON : false;  // informational Console output (tests set DEBUG_ON); errors always print

var TOKENS = ["live_value_arc", "live_value_arc_zombie", "live_dial_fg", "live_dial_fg_zombie",
    "live_dial_needle", "live_dial_needle_zombie", "live_control_fg", "live_control_zombie",
    "live_value_bar", "live_control_selection", "live_control_fg_off", "live_control_fg_off_zombie", "live_control_fg_on", "live_control_fg_on_zombie", "live_surface_bg", "live_control_bg"];

var NODE_COUNT = 6;      // EQ nodes, numbered from 1
var SELECT_MIX = 0.14;   // selected menu background: the surface colour mixed this far towards white

// Colour attributes per box kind: [attribute, normal token, dim token]
var KINDS = {
    dial: [["activedialcolor", "live_value_arc", "live_value_arc_zombie"], ["activefgdialcolor", "live_dial_fg", "live_dial_fg_zombie"],
        ["activeneedlecolor", "live_dial_needle", "live_dial_needle_zombie"], ["textcolor", "live_control_fg", "live_control_zombie"]],
    // bar fill only: the value text keeps its normal colour so it stays readable (like Live's own devices when off)
    numbox: [["activeslidercolor", "live_value_bar", "live_value_arc_zombie"]],
    // Space controls without a sidechain: the value text dims too (not every box has a fill bar). The dimmed bar takes
    // the surface colour and the text a darker / lighter grey: the zombie bar and text colours are (nearly) equal.
    scNumbox: [["activeslidercolor", "live_value_bar", "live_surface_bg"], ["textcolor", "live_control_fg", "live_control_fg_off_zombie"]],
    menu: [["textcolor", "live_control_fg", "live_control_zombie"], ["tricolor", "live_control_fg", "live_control_zombie"]],
    text: [["activebgoncolor", "live_control_selection", "live_control_zombie"], ["activetextcolor", "live_control_fg_off", "live_control_fg_off_zombie"], ["activetextoncolor", "live_control_fg_on", "live_control_fg_on_zombie"]],
    label: [["textcolor", "live_control_fg", "live_control_zombie"]]
};

// State (defaults = the parameters' initial values: nodes 1 and 6 on; device is on until told otherwise)
var dimState = { device: 1, nodeOn: [1, 0, 0, 0, 0, 1], sel: 1, sc: 0 };

var COLOR_INLET = 2;   // inlet of the live.colors replies (the last one)

// The rule table: [varname, kind, function(state) -> true when dimmed] per control
var CONTROLS = [];

// Adds one rule for several controls of one kind (device off dims them in any case).
function addControls(names, kind, when) {
    var rule = function (s) { return !s.device || !!(when && when(s)); };
    for (var i = 0; i < names.length; i++) CONTROLS.push([names[i], kind, rule]);
}

// global parameters and switches: dimmed with the device only
addControls(["smoothAmt", "spreadOct", "focusAmt", "attackMs", "releaseMs", "maxCutDb", "maxBoostDb", "mixAmt", "outGainDb"], "numbox");
addControls(["deltaOn"], "text");

// Space does nothing without a sidechain source
var noSidechain = function (s) { return !s.sc; };
addControls(["spaceAmt", "spaceAttackMs", "spaceReleaseMs", "spaceFocusAmt", "spaceWidthAmt"], "scNumbox", noSidechain);
addControls(["lblSpace", "lblSpAtk", "lblSpRel", "lblSpFocus", "lblSpWidth"], "label", noSidechain);

// the knob labels belong to the selected node
addControls(["lblFreq", "lblAmt", "lblQ"], "label", function (s) { return !s.nodeOn[s.sel - 1]; });

// per node: the node's controls dim while it is off (its switch is drawn by node_strip.js)
function addNode(n) {
    var nodeOff = function (s) { return !s.nodeOn[n - 1]; };
    addControls(["n" + n + "Freq", "n" + n + "Amt", "n" + n + "Q"], "dial", nodeOff);
    addControls(["n" + n + "Type"], "menu", nodeOff);
}
for (var node = 1; node <= NODE_COUNT; node++) addNode(node);

var colors = {};      // token -> [r, g, b, a] (current theme)
var receivedTokens = {};         // tokens received since the last request
var ready = false;    // all colours of the current theme known
var sent = {};        // varname -> "0" / "1" last dim state sent (cleared on theme change)
var sentSelected = [];   // node index -> selection last sent to its menu (cleared on theme change)

// Returns the dim state of every control as {varname: boolean} for a state object.
function dimRules(s) {
    var r = {};
    for (var i = 0; i < CONTROLS.length; i++) r[CONTROLS[i][0]] = !!CONTROLS[i][2](s);
    return r;
}

// Asks live.colors for all tokens (also called on theme change; the old colours stay until replaced).
function requestColors() {
    ready = false;
    receivedTokens = {};
    sent = {};
    sentSelected = [];
    for (var i = 0; i < TOKENS.length; i++) outlet(0, TOKENS[i]);
}

// Sends the background of every type menu whose selection changed since the last send.
function markSelection() {
    var s = colors.live_surface_bg;
    var grey = [s[0] + SELECT_MIX * (1 - s[0]), s[1] + SELECT_MIX * (1 - s[1]), s[2] + SELECT_MIX * (1 - s[2]), s[3]];
    for (var n = 1; n <= NODE_COUNT; n++) {
        var selected = dimState.sel === n;
        if (sentSelected[n] === selected) continue;
        sentSelected[n] = selected;
        var c = selected ? grey : colors.live_control_bg;
        outlet(1, "script", "sendbox", "n" + n + "Type", "activebgcolor", c[0], c[1], c[2], c[3]);
    }
}

// Sends the colour attributes of every control whose dim state changed since the last send.
function refresh() {
    if (!ready) return;
    var d = dimRules(dimState);
    for (var i = 0; i < CONTROLS.length; i++) {
        var name = CONTROLS[i][0], dim = d[name] ? "1" : "0";
        if (sent[name] === dim) continue;
        sent[name] = dim;
        var attrs = KINDS[CONTROLS[i][1]];
        for (var j = 0; j < attrs.length; j++) {
            var c = colors[d[name] ? attrs[j][2] : attrs[j][1]];
            outlet(1, "script", "sendbox", name, attrs[j][0], c[0], c[1], c[2], c[3]);
        }
    }
    markSelection();
    if (DEBUG) post("smoothSpace: ui_dim refreshed\n");
}

// Integer on inlet 1 = device on / off.
function msg_int(v) {
    if (inlet === 1) { dimState.device = Number(v); refresh(); }
}

// Float on inlet 1 (live.thisdevice outputs may arrive as floats).
function msg_float(v) { msg_int(v); }

// Bang on the colour inlet (device loaded / theme changed) = request the colours again.
function bang() { if (inlet === COLOR_INLET) requestColors(); }

// Inlet 0: parameter stream (node switches), selected node, sidechain state. Colour inlet: `<token> r g b a` from live.colors.
function anything() {
    if (inlet === 0) {
        var m = /^n([1-6])On$/.exec(messagename);
        if (m) dimState.nodeOn[m[1] - 1] = Number(arguments[0]);
        else if (messagename === "selNode") dimState.sel = Number(arguments[0]);
        else if (messagename === "scOn") dimState.sc = Number(arguments[0]);
        else return;
        refresh();
        return;
    }
    if (inlet !== COLOR_INLET || arguments.length < 4 || TOKENS.indexOf(messagename) < 0) return;
    colors[messagename] = [Number(arguments[0]), Number(arguments[1]), Number(arguments[2]), Number(arguments[3])];
    receivedTokens[messagename] = true;
    if (!ready && Object.keys(receivedTokens).length >= TOKENS.length) { ready = true; refresh(); }
}
