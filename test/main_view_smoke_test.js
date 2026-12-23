// main_view_smoke_test.js - jsc smoke test for main_view.js (v8ui entry) with the host mocks of test/mocks.js
// What: loads main_view.js, checks the module loader, binds fake meta / spec buffers, feeds parameter echoes and checks
//       the recorded drawing: layers present / absent (Delta, Analyze, sidechain), handle and range positions
//       (hand-computed from the axes), chip / max-cut texts, repaint only on change, theme tokens, info icon.
// Why:  quick check that the entry file draws what the display rules say, without the golden regression. The number of
//       loaded modules asserted here is the "loader_modules" value in project.json.
// Run:  jsc test/main_view_smoke_test.js -- <project root>   (tools/run_tests.py does this). Prints "MAIN VIEW TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
load(ROOT + "test/mocks.js");
load(ROOT + "test/fixtures.js");
TEST.root = ROOT;
var NMOD = 12;

var fails = [], nChecks = 0;
function check(c, msg) { nChecks++; if (!c) fails.push(msg); }
// fresh(mode): reload main_view.js with the given require mode and a clean recorder
function fresh(mode) {
    TEST.reqMode = mode; TEST.cache = {}; TEST.reqLog = []; TEST.posts = []; TEST.out = [];
    mgraphics.size = [360, 125]; mgraphics.cmds = [];
    FX.reset();
    DEBUG_ON = true;
    load(ROOT + "main_view.js");
}
// frame(): poll once, clear the recorder, paint
function frame() { bang(); mgraphics.cmds = []; paint(); }
function cmds(prefix) { return mgraphics.cmds.filter(function (c) { return c.indexOf(prefix) === 0; }); }
function texts() { return cmds("show_text ").map(function (c) { return c.substr(10); }); }
function nums(c) { return c.split(" ").slice(1).map(Number); }
// arcAt(x, y, r): number of circles of radius r at (x, y)
function arcAt(x, y, r) {
    return cmds("arc ").map(nums).filter(function (a) { return Math.abs(a[0] - x) < 0.01 && Math.abs(a[1] - y) < 0.01 && a[2] === r; }).length;
}
function has(c) { return mgraphics.cmds.indexOf(c) >= 0; }
// hueLine(): the 10-stop frequency gradient (first stop #ff4d5e at alpha 0.9)
function hueLine() { return cmds("set_source ").filter(function (c) { return c.split(" ")[5] === "0,1,0.301961,0.368627,0.9"; }); }
// violetFills(): gradients whose stops are the Space violet
function violetFills() { return cmds("set_source ").filter(function (c) { return c.indexOf(",0.784314,0.658824,1,") >= 0; }); }
function greyFill() { return cmds("set_source ").filter(function (c) { return c.indexOf(",0.603922,0.603922,0.603922,0.14") >= 0; }); }

var lx = function (f) { return 8 + Math.log(f / 20) / Math.log(1000) * 344; };   // x of a frequency at width 360

["dot", "bare"].forEach(function (mode) {
    fresh(mode);
    check(modulesOk === true, mode + ": modulesOk");
    check(TEST.reqLog.length === NMOD, mode + ": " + NMOD + " modules loaded, got " + TEST.reqLog.length);
    check(TEST.posts.length === 1 && TEST.posts[0] === "smotheSpace: modules loaded via " + (mode === "dot" ? "./sub/name" : "bare name"), mode + ": loader line: " + TEST.posts.join("|"));
});

fresh("dot");
check(outlets === 3, "3 outlets");
// defaults before any echo = the Param defaults declared in the gen~ file
var gen = read(ROOT + "gen/main.genexpr"), decl = {}, re = /\b(\w+)\((-?[\d.]+)(?:, min=[^,)]*, max=[^)]*)?\)/g, m;
gen.split("\n").forEach(function (line) { if (line.indexOf("Param ") === 0) { var code = line.split("//")[0]; while ((m = re.exec(code)) !== null) decl[m[1]] = Number(m[2]); } });
var wrong = Object.keys(params).filter(function (k) { return decl[k] !== params[k]; });
check(Object.keys(params).length === 39 && wrong.length === 0, "param defaults differ from gen~: " + wrong.join(","));
buffers("m", "s");
FX.setMeta({ mainL: -30, mainR: -30 });
FX.setSpec({ peak: 30, cut: 7 });
frame();
var t = texts();
check(t.indexOf("Auto +18 dB") >= 0, "chip: " + t.join("|"));
check(t.indexOf("max cut -7.0 dB @ 670 Hz") >= 0, "max cut text: " + t.join("|"));
check(t.indexOf("100") >= 0 && t.indexOf("1k") >= 0 && t.indexOf("10k") >= 0 && t.indexOf("+100") >= 0 && t.indexOf("-100") >= 0, "axis labels");
check(t.indexOf("Auto +18 dB") > t.indexOf("10k"), "second row texts drawn after the axis labels");
check(hueLine().length >= 1, "hue gradient used");
check(greyFill().length === 1, "grey output fill");
check(has("set_dash 1 2"), "dotted input outline");
check(has("set_line_width 2.2"), "smoothed line");
check(violetFills().length === 0 && !has("set_dash 2 2"), "no sidechain layers without sidechain");
// default nodes 1 (60 Hz) and 6 (16 kHz), -100 % -> y = 62.5 + 52.5
check(arcAt(lx(60), 115, 6) >= 1 && arcAt(lx(16000), 115, 6) >= 1 && cmds("arc ").map(nums).filter(function (a) { return a[2] === 6; }).length === 4, "two handles (fill + ring)");
check(!cmds("rectangle ").some(function (c) { var a = nums(c); return a[3] === 125 && a[2] < 360; }), "no dimming at full range");
// parameter echoes move things
// echo(name, v): a parameter echo as Max delivers it
function echo(name, v) { messagename = name; anything(v); }
echo("n2On", 1); echo("n2Freq", 200); echo("n2Amt", 0.5); echo("selNode", 2);
selNode(2); echo("rangeLoHz", 200); echo("rangeHiHz", 2000); frame();
check(arcAt(lx(200), 36.25, 6) === 2, "handle 2 follows the echoes");
var arcs = cmds("arc ").map(nums).filter(function (a) { return a[2] === 6; });
check(Math.abs(arcs[arcs.length - 1][0] - lx(200)) < 0.01, "selected node drawn last");
var dims = cmds("rectangle ").map(nums).filter(function (a) { return a[3] === 125 && a[2] < 360; });
check(dims.length === 2 && Math.abs(dims[0][2] - lx(200)) < 0.01 && Math.abs(dims[1][0] - lx(2000)) < 0.01, "outside the range dimmed: " + JSON.stringify(dims));
check(texts().indexOf("200 Hz") >= 0 && texts().indexOf("2.0 k") >= 0, "range labels");

// repaint only on change
bang(); var n0 = TEST.nRedraw; bang(); bang();
check(TEST.nRedraw === n0, "no redraw without change");
FX.setSpec({ peak: 30, cut: 3 }); bang();
check(TEST.nRedraw === n0 + 1, "redraw after data change");
echo("unknownThing", 5); check(TEST.nRedraw === n0 + 1, "unknown message ignored");

// Delta: only cut colours + colourful line
echo("deltaOn", 1); frame();
check(greyFill().length === 0 && !has("set_dash 1 2") && !has("set_line_width 2.2"), "delta hides neutral layers");
check(hueLine().length >= 1, "delta keeps the output line");
echo("deltaOn", 0);

// Space cut with sidechain
FX.setSpec({ space: 25 }); FX.setMeta({ mainL: -30, scL: -20 }); echo("spaceAmt", 1); frame();
check(violetFills().length === 1, "violet Space cut");
check(has("set_dash 2 2"), "dashed sidechain spectrum");

// Analyze off: no spectrum, no cut colours; curve, range lines, handles stay
analyzeOn(0); frame();
check(cmds("set_source ").length === 0 && !has("set_dash 2 2"), "analyze off: no spectrum");
check(texts().indexOf("200 Hz") >= 0 && arcAt(lx(200), 36.25, 6) === 2, "analyze off keeps lines and handles");
check(!texts().some(function (s) { return s.indexOf("max cut") === 0 || s.indexOf("Auto") === 0; }), "analyze off: no data texts");
analyzeOn(1);

// hover readout
onidle(lx(1000), 60); frame();
check(texts().some(function (s) { return s.indexOf("1.00 kHz  B4  ") === 0; }), "hover: " + texts().join("|"));
onidleout(); frame();
check(!texts().some(function (s) { return s.indexOf("1.00 kHz") === 0; }), "hover hidden");

// info icon: bottom right corner, click leaves through outlet 2; update dot
TEST.out = []; onclick(100, 60, 1); check(TEST.out.length === 0, "no click elsewhere");
onclick(352, 117, 1); check(TEST.out.join("|") === "2 bang", "icon click: " + TEST.out.join("|"));
frame(); check(arcAt(352, 117, 5) >= 1 && arcAt(356, 113, 2) === 0, "icon without dot");
updateDot(1); frame(); check(arcAt(356, 113, 2) === 1, "update dot");

// theme tokens
TEST.out = []; theme();
check(TEST.out.join("|") === "0 live_value_arc|0 live_control_selection|0 live_control_fg|0 live_control_fg_zombie|0 live_record", "tokens: " + TEST.out.join("|"));
messagename = "live_value_arc"; anything(0.25, 0.5, 0.75, 1); frame();
check(has("set_source_rgba 0.25 0.5 0.75 1.0") || has("set_source_rgba 0.25 0.5 0.75 1"), "theme colour used");
messagename = "live_control_fg"; anything(0.05, 0.05, 0.05, 1); frame();
check(!cmds("set_source_rgba 0.05 0.05 0.05").length, "a light-theme dark foreground is not used on the dark canvas");

// unknown buffer
TEST.posts = [];
buffers("nope", "s");
check(TEST.posts.length === 1 && TEST.posts[0].indexOf("smotheSpace: buffers() failed") === 0, "unknown buffer: one error line");
frame();

// ---------------- editing through the entry file
// sent(): outlet 1 messages since the last call, numbers to 2 decimals
function sent() {
    var out = TEST.out.filter(function (s) { return s.indexOf("1 ") === 0; }).map(function (s) {
        var a = s.split(" "); return a[1] + " " + Math.round(Number(a[2]) * 100) / 100;
    });
    TEST.out = [];
    return out.join("|");
}
var ay = function (a) { return 62.5 - a * 52.5; };
fresh("dot"); buffers("m", "s"); FX.setMeta({ mainL: -30, mainR: -30 }); FX.setSpec({ peak: 30, cut: 7 }); frame();
TEST.out = []; TEST.annot = [];
// press selects, drag sends and draws at once, the echo causes nothing
onclick(lx(16000), ay(-1), 1, 0, 0, 0, 0, 0);
check(sent() === "selNode 6", "press selects node 6");
ondrag(lx(5000), ay(-0.5), 1, 0, 0, 0, 0, 0);
check(sent() === "n6Freq 5000|n6Amt -0.5", "drag sends freq and amount");
frame(); check(arcAt(lx(5000), ay(-0.5), 6) === 2, "handle drawn at the dragged position before any echo");
var rd = TEST.nRedraw;
echo("n6Freq", params.n6Freq); echo("n6Amt", -0.5); selNode(6);
check(sent() === "" && TEST.nRedraw === rd, "echo: no send, no repaint");
ondrag(lx(5000), ay(-0.5), 0, 0, 0, 0, 0, 0); ondrag(lx(900), 20, 0, 0, 0, 0, 0, 0);
check(sent() === "", "nothing sent on / after release");
onclick(lx(5000), ay(-0.5), 1, 0, 0, 0, 1, 0); check(sent() === "n6On 0", "alt-click");
ondblclick(lx(1000), ay(0.4), 1, 0, 0, 0, 0, 0);
check(sent() === "n2Freq 1000|n2Amt 0.4|n2Width 1|n2On 1|selNode 2", "double-click creates node 2");
check(params.n2On === 1 && sel === 2, "new node applied locally");
// keyboard: consumed keys return 1, others 0
check(onkeydown(0, 30, 1, 0, 0, 0, 0, 0) === 1 && sent() === "n2Amt 0.45", "arrow up");
check(onkeydown(0, 29, 1, 0, 1, 0, 0, 0) === 1 && sent() === "n2Freq 1259.92", "shift right");
check(onkeydown(0, 29, 1, 1, 0, 0, 0, 0) === 0 && sent() === "", "Command + arrow is left to Live");
check(onkeydown(97, 97, 1, 0, 0, 0, 0, 0) === 0, "letter not consumed");
check(onkeydown(127, 127, 1, 0, 0, 0, 0, 0) === 1 && sent() === "n2On 0", "delete");
check(onkeydown(127, 127, 1, 0, 0, 0, 0, 0) === 1 && sent() === "", "delete on an Off node is still consumed");
// range line: highlight on hover, drag, reset
echo("rangeLoHz", 100);
TEST.annot = [];
onidle(lx(100), 80); frame();
var white = mgraphics.cmds.map(function (c, i) { return /^set_source_rgba 1 1 1 1$/.test(c) ? mgraphics.cmds[i + 1] : null; }).filter(Boolean);
check(white.join() === "set_line_width 1.5", "hovered range line white 1.5 px: " + white.join("|"));
onidle(lx(100) + 1, 81);
check(TEST.annot.length === 1 && /^Range Low/.test(TEST.annot[0]), "annotation once per element: " + TEST.annot.join("|"));
onidle(lx(1000), 40);
check(TEST.annot.length === 2 && /Double-click/.test(TEST.annot[1]), "annotation of the empty display");
onidle(352, 117);
check(TEST.annot.length === 3 && /project page/.test(TEST.annot[2]), "annotation of the icon");
onidle(30, 17);
check(TEST.annot.length === 4 && /gain/.test(TEST.annot[3]), "annotation of the chip");
TEST.out = []; onclick(lx(100), 80, 1, 0, 0, 0, 0, 0); ondrag(lx(300), 30, 1, 0, 0, 0, 0, 0);
check(sent() === "rangeLoHz 300", "range drag");
ondrag(lx(300), 30, 0, 0, 0, 0, 0, 0);
ondblclick(lx(300), 30, 1, 0, 0, 0, 0, 0); check(sent() === "rangeLoHz 20", "range reset");
// info icon disc: opaque canvas colour with clearance, so the Range High line stops short of the icon
onidleout(); frame(); check(arcAt(352, 117, 7) === 1, "icon backing disc");

// hover readout: with data level and cut; without data or with Analyze off frequency and note only
onidle(lx(1000), 60); frame();
check(texts().some(function (s) { return /^1\.00 kHz  B4  -?[\d.]+ dB  cut [\d.-]+ dB$/.test(s); }), "full readout: " + texts().join("|"));
analyzeOn(0); frame();
check(texts().indexOf("1.00 kHz  B4") >= 0, "analyze off readout: " + texts().join("|"));
analyzeOn(1);
fresh("dot"); onidle(lx(1000), 60); frame();
check(texts().indexOf("1.00 kHz  B4") >= 0, "no data readout: " + texts().join("|"));

// tracking notches: third buffer name, slots in frames 60..65 (channel 1 index, channel 2 depth)
fresh("dot");
TEST.store.g = { frames: 66, chans: 2, d: [new Float64Array(66), new Float64Array(66)] };
buffers("m", "s", "g"); FX.setMeta({ mainL: -30, mainR: -30 }); FX.setSpec({}); frame();
check(texts().indexOf("max cut -0.0 dB") >= 0, "no slot: no cut: " + texts().join("|"));
TEST.store.g.d[0][60] = 30.2; TEST.store.g.d[1][60] = 5; frame();
check(texts().indexOf("max cut -5.0 dB @ 670 Hz") >= 0, "notch in the readout: " + texts().join("|"));
var rn = TEST.nRedraw; bang(); check(TEST.nRedraw === rn, "unchanged slots: no repaint");
TEST.posts = []; buffers("m", "s", "nope");
check(TEST.posts.filter(function (x) { return x.indexOf("smotheSpace: buffers() failed") === 0; }).length === 1, "unknown gains buffer: one error line");
frame(); check(texts().indexOf("max cut -0.0 dB") >= 0, "without gains the view keeps running");

// loader failure
fresh("none");
check(modulesOk === false, "none: modulesOk false");
var errs = TEST.posts.filter(function (p) { return p.indexOf("smotheSpace: could not load module") === 0; });
check(errs.length === NMOD && !TEST.posts.some(function (p) { return p.indexOf("modules loaded via") >= 0; }), "none: error lines " + errs.length);
frame();
check(texts().some(function (s) { return s.indexOf("module load failed") >= 0; }), "red hint painted");

if (fails.length) { print("MAIN VIEW TEST FAILED: " + fails.join("; ")); quit(1); }
print("MAIN VIEW TEST OK (" + nChecks + " checks)");
