// node_strip_test.js - jsc test of node_strip.js (v8ui node strip) and js/view/strip_view.js with the host mocks
// What: loads the entry file, feeds parameter echoes and mouse events and checks the set messages, the recorded
//       drawing (bottom row of the six node cells: On square and node number as a centred pair, selection, dimming,
//       no filter icon and no other text), repaint counts and the Info View texts. Positions are hand-computed from
//       the layout rules (360 x 11 px: 6 cells, gap 2).
// Why:  the strip writes real Live parameters; a wrong hit area would change the sound.
// Run:  jsc test/node_strip_test.js -- <project root>. Prints "NODE STRIP TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
load(ROOT + "test/mocks.js");
TEST.root = ROOT;

var fails = [], nChecks = 0;
function check(c, msg) { nChecks++; if (!c) fails.push(msg); }
var info = [];
var box = { message: function (m, v) { if (m === "annotation") info.push(v); } };
// fresh(mode): reload node_strip.js with the given require mode and a clean recorder
function fresh(mode) {
    TEST.reqMode = mode; TEST.cache = {}; TEST.reqLog = []; TEST.posts = []; TEST.out = []; info = [];
    mgraphics.size = [360, 11]; mgraphics.cmds = [];
    load(ROOT + "node_strip.js");
}
function frame() { mgraphics.cmds = []; paint(); }
function cmds(prefix) { return mgraphics.cmds.filter(function (c) { return c.indexOf(prefix) === 0; }); }
function texts() { return cmds("show_text ").map(function (c) { return c.substr(10); }); }
function echo(name, v) { messagename = name; anything(v); }
// colorOf(cmd): the source colour in force when the drawing command cmd was recorded (first match)
function colorOf(cmd) {
    var last = "";
    for (var i = 0; i < mgraphics.cmds.length; i++) {
        var c = mgraphics.cmds[i];
        if (c.indexOf("set_source_rgba ") === 0) last = c.substr(16);
        if (c === cmd) return last;
    }
    return null;
}
// click(x, y): one press; returns the messages it sent
function click(x, y) { TEST.out = []; onclick(x, y, 1, 0, 0, 0, 0, 0); return TEST.out.join("|"); }

["dot", "bare"].forEach(function (mode) {
    fresh(mode);
    check(modulesOk === true && TEST.reqLog.length === 1 && TEST.posts.length === 0, mode + ": module loads silently: " + TEST.posts.join("|"));
});
fresh("none");
check(modulesOk === false && TEST.posts.length === 1 && TEST.posts[0].indexOf("smotheSpace: could not load module strip_view.js") === 0, "loader failure: one line: " + TEST.posts.join("|"));
frame(); check(texts().length === 1, "loader failure: hint painted");
check(click(5, 5) === "", "loader failure: clicks send nothing");

fresh("dot");
check(outlets === 2, "2 outlets");
var gen = read(ROOT + "gen/fft_engine.genexpr") + "\n" + read(ROOT + "gen/io.genexpr"), decl = {}, re = /\b(\w+)\((-?[\d.]+)(?:, min=[^,)]*, max=[^)]*)?\)/g, m;
gen.split("\n").forEach(function (line) { if (line.indexOf("Param ") === 0) { var code = line.split("//")[0]; while ((m = re.exec(code)) !== null) decl[m[1]] = Number(m[2]); } });
var wrong = Object.keys(params).filter(function (k) { return decl[k] !== params[k]; });
check(Object.keys(params).length === 6 && wrong.length === 0, "On defaults differ from gen~: " + wrong.join(","));

// drawing. Cells at 360 x 11: x = 0, 60, 121, 181, 241, 302; widths 58, 59, 58, 58, 59, 58; full height.
// On square 9 x 9 at y 1 (cell 1: x 20, cell 2: x 81, cell 3: x 141), number 4 px right of it, baseline y 9.
// On hit area: square + 3 px left / right, full height (cell 2: x 78..93).
var ACCENT = "1 0.655 0.2 1";
echo("n2On", 1); selNode(2); frame();
check(texts().join("") === "123456", "the only texts are the node numbers: " + texts().join("|"));
check(cmds("move_to 33 9").length === 1 && cmds("move_to 94 9").length === 1, "numbers right of the squares: " + cmds("move_to").join("|"));
check(colorOf("rectangle 20 1 9 9") === ACCENT && colorOf("rectangle 81 1 9 9") === ACCENT, "On squares filled in the accent colour");
check(cmds("rectangle 141 1 9 9").length === 1 && colorOf("rectangle 141 1 9 9") !== ACCENT, "Off square not filled (node 3)");
check(colorOf("rectangle 60 0 59 11") !== null && colorOf("rectangle 302 0 58 11") !== null, "cells use the full height, gap 2");
check(colorOf("rectangle 60.5 0.5 58 10") === ACCENT, "selected cell: 1 px accent outline");
check(colorOf("rectangle 0.5 0.5 57 10") !== null && colorOf("rectangle 0.5 0.5 57 10") !== ACCENT, "unselected cell: plain frame");
check(cmds("set_source_rgba 1 0.655 0.2 0.25").length === 1, "one tinted background");
check(cmds("set_line_width 2").length === 0, "no heavy frame");
check(Number(String(colorOf("rectangle 121 0 58 11")).split(" ")[3]) < Number(String(colorOf("rectangle 0 0 58 11")).split(" ")[3]), "Off cell dimmer");
check(cmds("curve_to").length === 0, "no filter icon (the menus above show the shape)");
echo("n1On", 0); frame();
check(colorOf("show_text 1").indexOf("0.541 0.541 0.541") === 0, "number of an Off node dimmed");

// repaint only on change; echoes and selNode never send
fresh("dot"); selNode(2); TEST.out = []; var n0 = TEST.nRedraw;
echo("n2Type", 2); echo("selNode", 2); selNode(2); echo("unknownThing", 3); echo("smoothAmt", 0.2);
echo("n2Freq", 500); echo("n2Amt", 0.6); echo("n2Width", 2);
check(TEST.nRedraw === n0, "no redraw without a visible change");
echo("n4On", 1);
check(TEST.nRedraw === n0 + 1, "redraw on visible changes");
echo("n4On", 1); echo("n1On", 1);                // the same values again
check(TEST.nRedraw === n0 + 1, "no redraw for an echo with the same value: " + (TEST.nRedraw - n0));
echo("n4On", 0);
check(TEST.nRedraw === n0 + 2, "redraw for a new value: " + (TEST.nRedraw - n0));
check(TEST.out.length === 0 && TEST.posts.length === 0, "echoes send and print nothing");

// clicks
fresh("dot");
check(click(110, 5) === "1 selNode 2", "beside the number selects: " + TEST.out.join("|"));
check(click(62, 0) === "1 selNode 2", "left margin selects, never changes the type: " + TEST.out.join("|"));
check(click(360 - 1, 10) === "1 selNode 6", "last cell corner: " + TEST.out.join("|"));
check(click(59, 5) === "" && click(10, 11) === "", "gap and outside send nothing");
check(click(85, 5) === "1 selNode 2|1 n2On 1", "square toggles on: " + TEST.out.join("|"));
check(click(78, 0) === "1 selNode 2|1 n2On 0", "hit area corner toggles off: " + TEST.out.join("|"));
check(click(92, 10) === "1 selNode 2|1 n2On 1", "other hit area corner: " + TEST.out.join("|"));
check(click(93, 5) === "1 selNode 2" && click(77, 5) === "1 selNode 2", "just outside the hit area selects");
echo("n1On", 0); check(click(24, 5) === "1 selNode 1|1 n1On 1", "toggle follows the echo: " + TEST.out.join("|"));
TEST.out = []; onclick(85, 5, 0); check(TEST.out.length === 0, "release is not a click");
check(typeof ondblclick === "undefined", "no ondblclick handler (every press arrives in onclick once)");

// hover + Info View text
fresh("dot"); n0 = TEST.nRedraw;
onidle(85, 5); onidle(86, 6);
check(info.length === 1 && info[0].indexOf("Node 2 On") === 0, "info On: " + info.join("|"));
check(TEST.nRedraw === n0 + 1, "one redraw for one hovered element");
frame(); check(colorOf("rectangle 80.5 0.5 10 10") !== null, "square highlighted");
onidle(110, 5);
check(info.length === 2 && info[1].indexOf("Node 2:") === 0, "info per element: " + info.join("|"));
check(String(info[1]).indexOf("Double-click the display to add a node") >= 0 && String(info[1]).indexOf("Alt-click a node there to switch it off") >= 0, "removed hints stay in the Info text: " + info[1]);
check(info.join(" ").indexOf("cycle") < 0, "nothing cycles");
n0 = TEST.nRedraw; onidle(59, 5);                // the gap between cells 1 and 2
check(info.length === 2 && TEST.nRedraw === n0 + 1, "over a gap: text kept, highlight redrawn: " + info.join("|"));
onidle(110, 5);
check(info.length === 2, "back on the same element: nothing resent: " + info.join("|"));
onidle(85, 5); n0 = TEST.nRedraw; onidleout(); onidleout();
check(info.length === 3 && info[2].indexOf("Node 2 On") === 0, "text kept on leave: " + info.join("|"));
check(TEST.nRedraw === n0 + 1, "one redraw on leave");
frame(); check(colorOf("rectangle 80.5 0.5 10 10") === null, "highlight removed");
onidle(85, 5);
check(info.length === 3, "re-entering the same element: nothing resent: " + info.join("|"));

// theme colours
TEST.out = []; theme();
check(TEST.out.join("|") === "0 live_value_arc|0 live_control_selection|0 live_control_fg|0 live_control_fg_zombie|0 live_surface_bg|0 live_control_bg|0 live_contrast_frame", "tokens: " + TEST.out.join("|"));
messagename = "live_surface_bg"; anything(0.75, 0.75, 0.75, 1); messagename = "live_control_fg"; anything(0.05, 0.05, 0.05, 1); frame();
check(colorOf("rectangle 0 0 360 11") === "0.75 0.75 0.75 1", "device background from the theme");
check(colorOf("show_text 1") === "0.05 0.05 0.05 1", "light theme: dark text used");


// a selNode outside 1..6 outlines the last / first cell
fresh("dot"); selNode(9); frame();
check(colorOf("rectangle 302.5 0.5 57 10") === ACCENT, "selNode 9 selects cell 6");
selNode(0); frame();
check(colorOf("rectangle 0.5 0.5 57 10") === ACCENT, "selNode 0 selects cell 1");

// cell background and cell border each follow their own theme colour (cell 6: on, not selected)
messagename = "live_control_bg"; anything(0.2, 0.3, 0.4, 1); messagename = "live_contrast_frame"; anything(0.6, 0.7, 0.8, 1); frame();
check(colorOf("rectangle 302 0 58 11") === "0.2 0.3 0.4 1", "cell background: " + colorOf("rectangle 302 0 58 11"));
check(colorOf("rectangle 302.5 0.5 57 10") === "0.6 0.7 0.8 1", "cell border: " + colorOf("rectangle 302.5 0.5 57 10"));
if (fails.length) { print("NODE STRIP TEST FAILED (" + fails.length + "/" + nChecks + ")\n  " + fails.join("\n  ")); quit(1); }
print("NODE STRIP TEST OK (" + nChecks + " checks)");
