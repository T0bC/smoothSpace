// node_select_test.js - jsc test for node_select.js
// What: checks which `script sendbox` messages show the dials of the selected node and park the others: everything on
//       the first selection and on bang, only the changed nodes afterwards, and the shown rects equal the static patch.
// Run:  jsc test/node_select_test.js -- <project root>   (tools/run_tests.py does this). Prints "NODE SELECT TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var autowatch, inlets, outlets;
var outs = [], posts = [];
function outlet(n) { outs.push(Array.prototype.slice.call(arguments, 1).join(" ")); }
function post(s) { posts.push(String(s)); }
load(ROOT + "node_select.js");

function check(c, m) { if (!c) throw new Error("FAIL: " + m + "\n" + outs.join("\n")); }
function eq(a, b, m) { check(JSON.stringify(a) === JSON.stringify(b), m + ": " + JSON.stringify(a) + " != " + JSON.stringify(b)); }

var Y = { Freq: 15, Amt: 68, Q: 121 };
// Expected messages for node n shown (x 4) or parked (x 2000).
function node(n, shown) {
    var r = [];
    ["Freq", "Amt", "Q"].forEach(function (k) {
        r.push("script sendbox n" + n + k + " hidden " + (shown ? 0 : 1));
        r.push("script sendbox n" + n + k + " presentation_rect " + (shown ? 4 : 2000) + " " + Y[k] + " 50 39");
    });
    return r;
}
function all(sel) { var r = []; for (var n = 1; n <= 6; n++) r = r.concat(node(n, n === sel)); return r; }

eq([inlets, outlets], [1, 1], "inlets / outlets");
selNode(1);
eq(outs.slice().sort(), all(1).sort(), "first selection sends the full state");
outs = []; selNode(1);
eq(outs, [], "same node again: nothing");
selNode(3);
eq(outs.slice().sort(), node(1, false).concat(node(3, true)).sort(), "only the two changed nodes");
check(outs.indexOf("script sendbox n1Freq hidden 1") < outs.indexOf("script sendbox n3Freq hidden 0"), "old node hidden before the new one is shown");
["Freq", "Amt", "Q"].forEach(function (k) {
    var moved = outs.indexOf("script sendbox n3" + k + " presentation_rect 4 " + Y[k] + " 50 39");
    var shown = outs.indexOf("script sendbox n3" + k + " hidden 0");
    check(moved >= 0 && moved < shown, "n3" + k + ": in place before it is shown");
    var hid = outs.indexOf("script sendbox n1" + k + " hidden 1");
    var parked = outs.indexOf("script sendbox n1" + k + " presentation_rect 2000 " + Y[k] + " 50 39");
    check(hid >= 0 && hid < parked, "n1" + k + ": hidden before it is parked");
});
outs = []; bang();
eq(outs.slice().sort(), all(3).sort(), "bang resends everything");
outs = []; selNode(9.4);
eq(outs.slice().sort(), node(3, false).concat(node(6, true)).sort(), "out of range clamps to 6");
outs = []; selNode(0);
eq(outs.slice().sort(), node(6, false).concat(node(1, true)).sort(), "below the range clamps to 1");
outs = []; anything(1);
eq(outs, [], "other view messages ignored");
eq(posts, [], "Console silent");

// the shown rects equal node 1 as saved in the patch
var boxes = JSON.parse(read(ROOT + "src/patch/sections/10_nodes.json")).boxes;
["Freq", "Amt", "Q"].forEach(function (k) {
    var b = boxes.filter(function (x) { return x.box.varname === "n1" + k; })[0].box;
    eq(b.presentation_rect, [4, Y[k], 50, 39], "patch rect of n1" + k);
});
print("NODE SELECT TEST OK");
