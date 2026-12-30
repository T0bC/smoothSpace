// node_strip_test.js - jsc test of node_strip.js (v8ui node strip) and js/view/strip_view.js with the host mocks
// What: loads the entry file, feeds parameter echoes and mouse events and checks the set messages, the recorded
//       drawing (bottom row of the six node cells: On square and node number as a centred pair, selection, dimming,
//       no filter icon and no other text), repaint counts and the Info View texts. Positions are hand-computed from
//       the layout rules (360 x 12 px: 6 cells, gap 2).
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
    mgraphics.size = [360, 12]; mgraphics.cmds = [];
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
    check(modulesOk === true && TEST.reqLog.length === 2 && TEST.posts.length === 0, mode + ": modules load silently: " + TEST.posts.join("|"));
});
fresh("none");
check(modulesOk === false && TEST.posts.length === 2 && TEST.posts[0].indexOf("smoothSpace: could not load module strip_view.js") === 0 &&
    TEST.posts[1].indexOf("smoothSpace: could not load module theme.js") === 0, "loader failure: one line per module: " + TEST.posts.join("|"));
frame(); check(texts().length === 1, "loader failure: hint painted");
check(click(5, 5) === "", "loader failure: clicks send nothing");

fresh("dot");
check(outlets === 2, "2 outlets");
var sv = require("./js/view/strip_view.js");          // hit(x, y, W, H): pointer first, then the size
check(JSON.stringify(sv.hit(110, 5, 360, 12)) === '{"part":"number","node":2}', "hit: pointer (110, 5) is cell 2: " + JSON.stringify(sv.hit(110, 5, 360, 12)));
check(JSON.stringify(sv.hit(85, 5, 360, 12)) === '{"part":"on","node":2}' && sv.hit(59, 5, 360, 12) === null, "hit: On square and gap");
var gen = read(ROOT + "gen/fft_engine.genexpr") + "\n" + read(ROOT + "gen/io.genexpr"), decl = {}, re = /\b(\w+)\((-?[\d.]+)(?:, min=[^,)]*, max=[^)]*)?\)/g, m;
gen.split("\n").forEach(function (line) { if (line.indexOf("Param ") === 0) { var code = line.split("//")[0]; while ((m = re.exec(code)) !== null) decl[m[1]] = Number(m[2]); } });
var wrong = Object.keys(params).filter(function (k) { return decl[k] !== params[k]; });
check(Object.keys(params).length === 6 && wrong.length === 0, "On defaults differ from gen~: " + wrong.join(","));

// drawing. Cells at 360 x 12: x = 0, 60, 121, 181, 241, 302; widths 58, 59, 58, 58, 59, 58; full height. Drawn 1 px
// inside left and right, so the edges line up with the menu box above (cell 2: 61..118). A cell is the plain device
// surface, the selected one the surface mixed 14 % towards white (c + 0.14 * (1 - c)); no frame, no accent.
// On square 9 x 9 at y 2 (cell 1: x 20, cell 2: x 81, cell 3: x 141), number 4 px right of it, baseline y 10.
// On hit area: square + 3 px left / right, full height (cell 2: x 78..93).
var ACCENT = "1 0.655 0.2 1";
// isGrey(cmd, v): the colour in force at cmd is the opaque grey v
function isGrey(cmd, v) {
    var c = String(colorOf(cmd)).split(" ").map(Number);
    return c.length === 4 && [0, 1, 2].every(function (i) { return Math.abs(c[i] - v) < 1e-9; }) && c[3] === 1;
}
var CELLS = ["rectangle 1 0 56 12", "rectangle 61 0 57 12", "rectangle 122 0 56 12", "rectangle 182 0 56 12", "rectangle 242 0 57 12", "rectangle 303 0 56 12"];
// surface(s): the theme's device surface colour arrives
function surface(s) { messagename = "live_surface_bg"; anything(s, s, s, 1); }
echo("n2On", 1); selNode(2);
[[0.2, 0.312], [0.75, 0.785]].forEach(function (t) {          // a dark and a light theme: surface, selected grey
    surface(t[0]); frame();
    check(isGrey(CELLS[1], t[1]), "selected cell, surface " + t[0] + ": " + colorOf(CELLS[1]));
    [0, 2, 3, 4, 5].forEach(function (i) { check(isGrey(CELLS[i], t[0]), "cell " + (i + 1) + ", surface " + t[0] + ": " + colorOf(CELLS[i])); });
});
check(texts().join("") === "123456", "the only texts are the node numbers: " + texts().join("|"));
check(cmds("move_to 33 10").length === 1 && cmds("move_to 94 10").length === 1, "numbers right of the squares: " + cmds("move_to").join("|"));
check(colorOf("rectangle 20 2 9 9") === ACCENT && colorOf("rectangle 81 2 9 9") === ACCENT, "On squares filled in the accent colour");
check(cmds("rectangle 141 2 9 9").length === 1 && colorOf("rectangle 141 2 9 9") !== ACCENT, "Off square not filled (node 3)");
check(cmds("set_source_rgba 1 0.655 0.2 0.25").length === 0, "no accent tint");
// the only strokes are the frames of the Off squares (nodes 3, 4, 5): no cell frame, no outline
check(cmds("stroke").length === 3 && cmds("line_to").length === 0, "no cell frame or outline: " + cmds("stroke").length);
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
check(click(59, 5) === "" && click(10, 12) === "", "gap and outside send nothing");
check(click(85, 5) === "1 selNode 2|1 n2On 1", "square toggles on: " + TEST.out.join("|"));
check(click(78, 0) === "1 selNode 2|1 n2On 0", "hit area corner toggles off: " + TEST.out.join("|"));
check(click(92, 10) === "1 selNode 2|1 n2On 1", "other hit area corner: " + TEST.out.join("|"));
check(click(93, 5) === "1 selNode 2" && click(77, 5) === "1 selNode 2", "just outside the hit area selects");
echo("n1On", 0); check(click(24, 5) === "1 selNode 1|1 n1On 1", "toggle follows the echo: " + TEST.out.join("|"));
TEST.out = []; onclick(85, 5, 0); check(TEST.out.length === 0, "release is not a click");
check(typeof ondblclick === "undefined", "no ondblclick handler (every press arrives in onclick once)");

// hovering a cell beside the square: a faint 1 px frame in the fg colour, gone on leave
fresh("dot"); onidle(110, 5); frame();
check(colorOf("rectangle 61.5 0.5 56 11") === "0.878 0.878 0.878 0.3", "hovered cell: faint frame " + colorOf("rectangle 61.5 0.5 56 11"));
onidleout(); frame();
check(colorOf("rectangle 61.5 0.5 56 11") === null, "cell frame removed");

// hover + Info View text
fresh("dot"); n0 = TEST.nRedraw;
onidle(85, 5); onidle(86, 6);
check(info.length === 1 && info[0].indexOf("Node 2 On") === 0, "info On: " + info.join("|"));
check(TEST.nRedraw === n0 + 1, "one redraw for one hovered element");
frame(); check(colorOf("rectangle 80.5 1.5 10 10") !== null, "square highlighted");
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
frame(); check(colorOf("rectangle 80.5 1.5 10 10") === null, "highlight removed");
onidle(85, 5);
check(info.length === 3, "re-entering the same element: nothing resent: " + info.join("|"));

// theme colours
TEST.out = []; theme();
check(TEST.out.join("|") === "0 live_control_selection|0 live_control_fg|0 live_control_fg_zombie|0 live_surface_bg", "tokens: " + TEST.out.join("|"));
messagename = "live_surface_bg"; anything(0.75, 0.75, 0.75, 1); messagename = "live_control_fg"; anything(0.05, 0.05, 0.05, 1); frame();
check(colorOf("rectangle 0 0 360 12") === "0.75 0.75 0.75 1", "device background from the theme");
check(colorOf("show_text 1") === "0.05 0.05 0.05 1", "light theme: dark text used");


// a selNode outside 1..6 selects the last / first cell
fresh("dot"); surface(0.2); selNode(9); frame();
check(isGrey(CELLS[5], 0.312) && isGrey(CELLS[0], 0.2), "selNode 9 selects cell 6");
selNode(0); frame();
check(isGrey(CELLS[0], 0.312) && isGrey(CELLS[5], 0.2), "selNode 0 selects cell 1");

if (fails.length) { print("NODE STRIP TEST FAILED (" + fails.length + "/" + nChecks + ")\n  " + fails.join("\n  ")); quit(1); }
print("NODE STRIP TEST OK (" + nChecks + " checks)");
