// node_select.js - classic `js` object: shows the three knobs of the selected node, parks all others.
//
// What: the device has one set of knob places and 18 real live.dial parameters (Freq / Amount / Q of six nodes).
//       `selNode <n>` shows the dials of node n and hides + parks the dials of the other nodes off the device.
// Why:  every knob stays the node's own Live parameter (automation, mapping, undo) instead of a proxy.
// Inlet: `selNode <1..6>`, bang (device ready / preset loaded) = send the full state again; other view messages
//       are ignored.
// Outlet 0: `script sendbox <varname> hidden 0|1` and `... presentation_rect x y w h` for thispatcher. Only nodes
//       whose state changed are sent. Console: silent.

"use strict";
// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 1;
outlets = 1;

var NODE_COUNT = 6;      // EQ nodes, numbered from 1
var KNOBS = ["Freq", "Amt", "Q"];
var SLOT_X = 4, SLOT_Y = [15, 68, 121], SLOT_W = 50, SLOT_H = 39;   // MUST match the rects of node 1 in the patch
var PARK_X = 2000;       // off the device: a hidden box alone can keep its hit area

var selected = 1;        // node whose dials are shown (parameter default)
var sent = {};           // node number -> shown state last sent (0 / 1); empty = send everything

// Shows or parks the three dials of node n. A dial is visible only while it is in place: moved before it is shown,
// hidden before it is parked.
function place(n, show) {
    for (var k = 0; k < KNOBS.length; k++) {
        var name = "n" + n + KNOBS[k];
        if (!show) outlet(0, "script", "sendbox", name, "hidden", 1);
        outlet(0, "script", "sendbox", name, "presentation_rect", show ? SLOT_X : PARK_X, SLOT_Y[k], SLOT_W, SLOT_H);
        if (show) outlet(0, "script", "sendbox", name, "hidden", 0);
    }
    sent[n] = show;
}

// Sends the nodes whose state differs from the last send; the ones to hide first.
function update() {
    for (var show = 0; show <= 1; show++) {
        for (var n = 1; n <= NODE_COUNT; n++) {
            var want = n === selected ? 1 : 0;
            if (want === show && sent[n] !== want) place(n, want);
        }
    }
}

// selNode(n): the selected node changed.
function selNode(n) {
    selected = Math.max(1, Math.min(NODE_COUNT, Math.round(Number(n))));
    update();
}

// bang(): full state again.
function bang() {
    sent = {};
    update();
}

// anything(): other view state on the same bus is not used here.
function anything() {}

