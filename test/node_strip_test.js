// node_strip_test.js - jsc test of node_strip.js (v8ui node strip) and js/view/strip_view.js with the host mocks
// What: loads the entry file, feeds parameter echoes and mouse events and checks the set messages, the recorded
//       drawing (cell positions, On squares, selection, dimming, readout text, hint), repaint counts and the Info
//       View texts. Positions are hand-computed from the layout rules (360 px: 6 cells, gap 3).
// Why:  the strip writes real Live parameters; a wrong hit area or cycle would change the sound.
// Run:  jsc test/node_strip_test.js -- <project root>. Prints "NODE STRIP TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
load(ROOT + "test/mocks.js");
TEST.root = ROOT;

var fails = [], nChecks = 0;
function check(c, msg) { nChecks++; if (!c) fails.push(msg); }
var info = [];
var box = { message: function (m, v) { if (m === "annotation") info.push(v); } };
// font-size dependent text width (0.5 em per character), so that the hint decision can be computed by hand
var fontSize = 10;
mgraphics.set_font_size = function (s) { fontSize = s; mgraphics.cmds.push("set_font_size " + s); };
mgraphics.text_measure = function (s) { return [String(s).length * fontSize * 0.5, fontSize]; };
// fresh(mode): reload node_strip.js with the given require mode and a clean recorder
function fresh(mode) {
    TEST.reqMode = mode; TEST.cache = {}; TEST.reqLog = []; TEST.posts = []; TEST.out = []; info = [];
    mgraphics.size = [360, 32]; mgraphics.cmds = [];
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
check(click(5, 9) === "", "loader failure: clicks send nothing");

fresh("dot");
check(outlets === 2, "2 outlets");
var gen = read(ROOT + "gen/main.genexpr"), decl = {}, re = /\b(\w+)\((-?[\d.]+)(?:, min=[^,)]*, max=[^)]*)?\)/g, m;
gen.split("\n").forEach(function (line) { if (line.indexOf("Param ") === 0) { var code = line.split("//")[0]; while ((m = re.exec(code)) !== null) decl[m[1]] = Number(m[2]); } });
var wrong = Object.keys(params).filter(function (k) { return decl[k] !== params[k]; });
check(Object.keys(params).length === 30 && wrong.length === 0, "defaults differ from gen~: " + wrong.join(","));

// drawing. Cells at 360 px: x = 0, 61, 121, 182, 242, 303; widths 58, 57, 58, 57, 58, 57; height 18.
// Cell 1: number 2..11, On square x 16..27, type button x 32..56. Cell 2: number 63..72, square 77..88, button 92..116.
var CURVE = "0.31 0.765 0.851 1", ACCENT = "1 0.655 0.2 1";
echo("n2On", 1); selNode(2); echo("n2Freq", 1180); echo("n2Amt", 0.6); frame();
var digits = texts().slice(0, 6).join("");
check(digits === "123456", "cell numbers: " + digits);
check(colorOf("rectangle 16 4 11 11") === CURVE && colorOf("rectangle 77 4 11 11") === CURVE, "On squares filled");
check(colorOf("rectangle 137 4 11 11") !== CURVE, "Off square not filled (node 3)");
check(colorOf("rectangle 61.5 0.5 56 17") === ACCENT, "selected cell accent border");
check(colorOf("rectangle 0.5 0.5 57 17") !== ACCENT, "unselected cell has no accent border");
check(cmds("set_source_rgba 1 0.655 0.2 0.18").length === 1, "one tinted background");
check(colorOf("rectangle 121 0 58 18").split(" ")[3] < colorOf("rectangle 0 0 58 18").split(" ")[3], "Off cell dimmer");
check(cmds("curve_to").length === 10, "type icons: nodes 1, 6 (shelves, 1 curve each) + 2..5 (bells, 2 each) = 10; got " + cmds("curve_to").length);
var t = texts();
// Q of a band w octaves wide = 1 / (2^(w / 2) - 2^(-w / 2)): 1 oct = 1.41, 1.55 oct = 0.89, 0.5 oct = 2.87, 2 oct = 0.67
check(t.indexOf("Node 2 · Bell · 1.18 kHz · +60 % · Q 1.41") >= 0, "readout: " + t.join("|"));
check(t.indexOf("dbl-click: add node · Alt-click: off") >= 0, "hint shown");
selNode(3); frame();
check(texts().indexOf("Node 3 · Bell · 800 Hz · 0 % · Q 1.41 · off") >= 0, "off readout: " + texts().join("|"));
selNode(6); echo("n6Amt", -0.804); echo("n6Width", 1.55); echo("n6Freq", 12345); frame();
check(texts().indexOf("Node 6 · High Shelf · 12.3 kHz · -80 % · Q 0.89") >= 0, "shelf readout: " + texts().join("|"));
mgraphics.size = [300, 32]; frame();
// at 300 px: left 49 chars * 4 = 196, hint 36 chars * 3.5 = 126 -> no room
check(texts().indexOf("dbl-click: add node · Alt-click: off") < 0, "hint dropped when it would collide");
check(texts().indexOf("Node 6 · High Shelf · 12.3 kHz · -80 % · Q 0.89") >= 0, "left text kept");
mgraphics.size = [360, 32];
[[0.5, "Q 2.87"], [2, "Q 0.67"]].forEach(function (c) {
    echo("n6Width", c[0]); frame();
    check(texts().indexOf("Node 6 · High Shelf · 12.3 kHz · -80 % · " + c[1]) >= 0, c[0] + " oct reads " + c[1] + ": " + texts().join("|"));
});

// repaint only on change; echoes and selNode never send
selNode(2); TEST.out = []; var n0 = TEST.nRedraw;
echo("n2Freq", 1180); echo("selNode", 2); selNode(2); echo("unknownThing", 3); echo("smoothAmt", 0.2);
check(TEST.nRedraw === n0, "no redraw without a change");
echo("n4Freq", 100);
check(TEST.nRedraw === n0, "frequency of an unselected node is not drawn");
echo("n4On", 1); echo("n2Freq", 500);
check(TEST.nRedraw === n0 + 2, "redraw on visible changes");
check(TEST.out.length === 0 && TEST.posts.length === 0, "echoes send and print nothing");

// clicks
fresh("dot");
check(click(65, 9) === "1 selNode 2", "number selects: " + TEST.out.join("|"));
check(click(74, 9) === "1 selNode 2", "free cell area selects: " + TEST.out.join("|"));
check(click(360 - 2, 17) === "1 selNode 6", "last cell edge: " + TEST.out.join("|"));
check(click(59, 9) === "" && click(10, 19) === "" && click(10, 26) === "", "gap and readout send nothing");
check(click(82, 9) === "1 selNode 2|1 n2On 1", "square toggles on: " + TEST.out.join("|"));
check(click(82, 9) === "1 selNode 2|1 n2On 0", "second fast click toggles off: " + TEST.out.join("|"));
check(click(100, 9) === "1 selNode 2|1 n2Type 2", "type 1 -> 2: " + TEST.out.join("|"));
check(click(100, 9) === "1 selNode 2|1 n2Type 0", "type 2 -> 0: " + TEST.out.join("|"));
check(click(100, 9) === "1 selNode 2|1 n2Type 1", "type 0 -> 1: " + TEST.out.join("|"));
echo("n1On", 0); check(click(20, 9) === "1 selNode 1|1 n1On 1", "toggle follows the echo: " + TEST.out.join("|"));
TEST.out = []; onclick(82, 9, 0); check(TEST.out.length === 0, "release is not a click");
check(typeof ondblclick === "undefined", "no ondblclick handler (every press arrives in onclick once)");
frame(); check(texts().indexOf("Node 1 · Low Shelf · 60 Hz · -100 % · Q 1.41") >= 0, "click selects for the readout: " + texts().join("|"));

// hover + Info View text
fresh("dot"); n0 = TEST.nRedraw;
onidle(82, 9); onidle(83, 10);
check(info.length === 1 && info[0].indexOf("Node 2 On") === 0, "info On: " + info.join("|"));
check(TEST.nRedraw === n0 + 1, "one redraw for one hovered element");
frame(); check(colorOf("rectangle 76.5 3.5 12 12") !== null, "square highlighted");
onidle(100, 9); onidle(65, 9); onidle(10, 26);
check(info.length === 4 && info[1].indexOf("Node 2 Type") === 0 && info[2].indexOf("Node 2:") === 0 && info[3].indexOf("Selected node") === 0, "info per element: " + info.join("|"));
check(info[3] === "Selected node: type, frequency, amount and Q.", "readout info names Q: " + info[3]);
onidleout(); onidleout();
check(info.length === 5 && info[4] === "", "info cleared once on leave: " + info.join("|"));
frame(); check(colorOf("rectangle 76.5 3.5 12 12") === null, "highlight removed");

// theme colours
TEST.out = []; theme();
check(TEST.out.join("|") === "0 live_value_arc|0 live_control_selection|0 live_control_fg|0 live_control_fg_zombie|0 live_surface_bg|0 live_control_bg|0 live_contrast_frame", "tokens: " + TEST.out.join("|"));
messagename = "live_surface_bg"; anything(0.75, 0.75, 0.75, 1); messagename = "live_control_fg"; anything(0.05, 0.05, 0.05, 1); frame();
check(colorOf("rectangle 0 0 360 32") === "0.75 0.75 0.75 1", "device background from the theme");
check(colorOf("show_text Node 1 · Low Shelf · 60 Hz · -100 % · Q 1.41") === "0.05 0.05 0.05 1", "light theme: dark text used");

if (fails.length) { print("NODE STRIP TEST FAILED (" + fails.length + "/" + nChecks + ")\n  " + fails.join("\n  ")); quit(1); }
print("NODE STRIP TEST OK (" + nChecks + " checks)");
