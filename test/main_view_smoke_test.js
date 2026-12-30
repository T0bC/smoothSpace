// main_view_smoke_test.js - jsc smoke test for main_view.js (v8ui entry) with the host mocks of test/mocks.js
// What: loads main_view.js, checks the module loader, binds fake meta / display / view buffers, feeds parameter echoes and checks
//       the recorded drawing: layers present / absent (Delta, sidechain), handle and range positions
//       (hand-computed from the axes), chip / readout texts, repaint only on change, theme tokens, info icon,
//       system clock set back, hidden view (no paint: no buffer reads, display FFT muted; probe redraw; resume),
//       frequencies at the sample rate of the meta buffer (44.1 / 96 kHz, change while running, rate 0), width change
//       while running, pointer outside the view.
// Why:  quick check that the entry file draws what the display rules say, without the golden regression. The number of
//       loaded modules asserted here is the "loader_modules" value in project.json.
// Run:  jsc test/main_view_smoke_test.js -- <project root>   (tools/run_tests.py does this). Prints "MAIN VIEW TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
load(ROOT + "test/mocks.js");
load(ROOT + "test/fixtures.js");
TEST.root = ROOT;
var NMOD = 13;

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
function violetFills() { return cmds("set_source ").filter(function (c) { return c.indexOf(",0.72549,0.635294,0.901961,") >= 0; }); }
function violetStroke() { return has("set_source_rgba 0.72549 0.635294 0.901961 0.45"); }    // sidechain outline
function whiteRef() { return has("set_source_rgba 1 1 1 0.4"); }

var lx = function (f) { return 8 + Math.log(f / 20) / Math.log(1000) * 344; };   // x of a frequency at width 360

["dot", "bare"].forEach(function (mode) {
    fresh(mode);
    check(modulesOk === true, mode + ": modulesOk");
    check(TEST.reqLog.length === NMOD, mode + ": " + NMOD + " modules loaded, got " + TEST.reqLog.length);
    check(TEST.posts.length === 1 && TEST.posts[0] === "smoothSpace: modules loaded via " + (mode === "dot" ? "./sub/name" : "bare name"), mode + ": loader line: " + TEST.posts.join("|"));
});

fresh("dot");
check(outlets === 4, "4 outlets");
// defaults before any echo = the Param defaults declared in the two gen~ files; a view parameter without one fails
var gen = read(ROOT + "gen/fft_engine.genexpr") + "\n" + read(ROOT + "gen/io.genexpr"), decl = {}, re = /\b(\w+)\((-?[\d.]+)(?:, min=[^,)]*, max=[^)]*)?\)/g, m;
gen.split("\n").forEach(function (line) { if (line.indexOf("Param ") === 0) { var code = line.split("//")[0]; while ((m = re.exec(code)) !== null) decl[m[1]] = Number(m[2]); } });
var wrong = Object.keys(params).filter(function (k) { return decl[k] !== params[k]; });
check(Object.keys(params).length === 34 && wrong.length === 0, "param defaults differ from gen~: " + wrong.join(","));
// bind(): the buffers message as the patch sends it
function bind() { buffers("m", "d", "v"); }
var clock = 1000000;
Date.now = function () { return clock += 33; };
bind();
FX.setMeta({ mainL: -30, mainR: -30 });
FX.setSpec({ peak: 30, cut: 7 });
frame();
var t = texts();
check(t.indexOf("Auto +18 dB") >= 0, "chip: " + t.join("|"));
check(!t.some(function (s) { return s.indexOf("max cut") >= 0; }), "no max cut text: " + t.join("|"));
check(t.indexOf("100") >= 0 && t.indexOf("1k") >= 0 && t.indexOf("10k") >= 0 && t.indexOf("+100") >= 0 && t.indexOf("-100") >= 0, "axis labels");
check(t.indexOf("Auto +18 dB") > t.indexOf("10k"), "second row texts drawn after the axis labels");
check(hueLine().length >= 1, "hue gradient used");
check(whiteRef() && !has("set_dash 1 2") && !has("set_line_width 2.2"), "thin reference line, no dotted input, no halo");
check(cmds("set_source ").length === 2 && cmds("fill").length >= 1, "one cut gradient and the outline gradient");
check(!cmds("curve_to ").length || cmds("curve_to ").length < 40, "spectrum without splines");
check(violetFills().length === 0 && !violetStroke(), "no sidechain layers without sidechain");
// default nodes 1 (60 Hz) and 6 (16 kHz), 0 % -> on the centre line, y = 125 / 2
check(arcAt(lx(60), 62.5, 6) >= 1 && arcAt(lx(16000), 62.5, 6) >= 1 && cmds("arc ").map(nums).filter(function (a) { return a[2] === 6; }).length === 4, "two handles (fill + ring)");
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
["smoothAmt", "spaceAmt", "maxCutDb", "maxBoostDb", "mixAmt"].forEach(function (name) {
    var before = TEST.nRedraw; echo(name, 0.37);
    check(TEST.nRedraw === before, "an echo the picture does not use causes no redraw: " + name);
});

// Delta and output view: the outline only
echo("deltaOn", 1); frame();
check(!whiteRef() && cmds("set_source ").length === 1 && hueLine().length === 1, "delta: outline only");
echo("deltaOn", 0);
var rv = TEST.nRedraw; viewOut(1); check(TEST.nRedraw === rv + 1, "viewOut redraws"); frame();
check(!whiteRef() && cmds("set_source ").length === 1 && hueLine().length === 1, "output view: outline only");
viewOut(0); frame(); check(whiteRef(), "back to the normal view");
// output gain moves the outline of the output view
// firstY(): y of the first point of the last polyline drawn with the hue gradient
function firstY() {
    var at = mgraphics.cmds.indexOf(hueLine()[0]);
    for (var i = at; i >= 0; i--) if (mgraphics.cmds[i].indexOf("move_to ") === 0) return nums(mgraphics.cmds[i])[1];
}
viewOut(1); frame(); var y0 = firstY(); echo("outGainDb", 6); frame();
check(Math.abs((y0 - firstY()) - 6 * 103 / 66) < 0.01, "output gain raises the outline by 6 dB: " + (y0 - firstY()));
echo("outGainDb", 0); viewOut(0);

// Space cut with sidechain
FX.setSpec({ space: 25 }); FX.setMeta({ mainL: -30, scL: -20 }); frame();
check(violetFills().length === 1, "violet Space cut");
check(violetStroke() && has("set_source_rgba 0.72549 0.635294 0.901961 0.1"), "sidechain from the top: fill and outline");
FX.setSpec({}); frame(); check(violetStroke(), "sidechain shown without a Space cut");

// hover readout
onidle(lx(1000), 60); frame();
check(texts().some(function (s) { return s.indexOf("1.00 kHz  B4  ") === 0; }), "hover: " + texts().join("|"));
onidleout(); frame();
check(!texts().some(function (s) { return s.indexOf("1.00 kHz") === 0; }), "hover hidden");

// info icon: top right corner, click leaves through outlet 2; update dot
TEST.out = []; onclick(100, 60, 1); check(TEST.out.length === 0, "no click elsewhere");
onclick(352, 8, 1); check(TEST.out.join("|") === "2 bang", "icon click: " + TEST.out.join("|"));
frame(); check(arcAt(352, 8, 5) >= 1 && arcAt(356, 4, 2) === 0, "icon without dot");
updateDot(1); frame(); check(arcAt(356, 4, 2) === 1, "update dot");

// theme tokens
TEST.out = []; theme();
check(TEST.out.join("|") === "0 live_value_arc|0 live_control_selection|0 live_control_fg|0 live_control_fg_zombie|0 live_record", "tokens: " + TEST.out.join("|"));
messagename = "live_value_arc"; anything(0.25, 0.5, 0.75, 1); frame();
check(has("set_source_rgba 0.25 0.5 0.75 1.0") || has("set_source_rgba 0.25 0.5 0.75 1"), "theme colour used");
FX.setMeta({ mainL: -30 }); FX.setSpec({ peak: 30, cut: 7 }); bang(); frame();
check(has("set_source_rgba 0.25 0.5 0.75 0.35") && has("set_source_rgba 0.25 0.5 0.75 0.95"), "theme colour reaches the Smooth curve");
messagename = "live_control_fg"; anything(0.05, 0.05, 0.05, 1); frame();
check(!cmds("set_source_rgba 0.05 0.05 0.05").length, "a light-theme dark foreground is not used on the dark canvas");

// unknown buffer
TEST.posts = [];
buffers("nope", "d", "v");
check(TEST.posts.length === 1 && TEST.posts[0].indexOf("smoothSpace: buffers() failed") === 0, "unknown buffer: one error line");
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
fresh("dot"); bind(); FX.setMeta({ mainL: -30, mainR: -30 }); FX.setSpec({ peak: 30, cut: 7 }); frame();
TEST.out = []; TEST.annot = [];
// press selects, drag sends and draws at once, the echo causes nothing
onclick(lx(16000), ay(0), 1, 0, 0, 0, 0, 0);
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
check(params.n2On === 1 && selectedNode === 2, "new node applied locally");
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
onidle(352, 8);
check(TEST.annot.length === 3 && /project page/.test(TEST.annot[2]), "annotation of the icon");
onidle(30, 17);
check(TEST.annot.length === 4 && /gain/.test(TEST.annot[3]), "annotation of the chip");
TEST.out = []; onclick(lx(100), 80, 1, 0, 0, 0, 0, 0); ondrag(lx(300), 30, 1, 0, 0, 0, 0, 0);
check(sent() === "rangeLoHz 300", "range drag");
ondrag(lx(300), 30, 0, 0, 0, 0, 0, 0);
ondblclick(lx(300), 30, 1, 0, 0, 0, 0, 0); check(sent() === "rangeLoHz 20", "range reset");
// info icon disc: opaque canvas colour with clearance, so the Range High line stops short of the icon
onidleout(); frame(); check(arcAt(352, 8, 7) === 1, "icon backing disc");

// hover readout: with data level and cut; without data frequency and note only
onidle(lx(1000), 60); frame();
check(texts().some(function (s) { return /^1\.00 kHz  B4  -?[\d.]+ dB  cut [\d.-]+ dB$/.test(s); }), "full readout: " + texts().join("|"));
fresh("dot"); onidle(lx(1000), 60); frame();
check(texts().indexOf("1.00 kHz  B4") >= 0, "no data readout: " + texts().join("|"));

// the per-bin cuts of the engine are drawn and read out: bins 27..31 around 670 Hz, 5 dB
fresh("dot"); bind(); FX.setMeta({ mainL: -30, mainR: -30 }); FX.setSpec({}); frame();
check(cmds("set_source ").length === 1, "no cut: outline only");
// cutAt670(): the cut shown by the pointer readout over 670 Hz
function cutAt670() { onidle(lx(670), 60); frame(); var m = texts().join("|").match(/dB  cut ([\d.-]+) dB/); onidleout(); return m ? m[1] : "none"; }
check(cutAt670() === "0.0", "no cut: " + cutAt670());
for (var bin = 27; bin <= 31; bin++) TEST.store.d.d[1][bin] = 5;
frame();
check(cutAt670() === "5.0", "cut in the readout: " + cutAt670());
check(cmds("set_source ").length === 2, "cut layer: " + cmds("set_source ").length);
frame(); var rn = TEST.nRedraw; bang(); check(TEST.nRedraw === rn, "unchanged data: no repaint");
// no view buffer: grid and curve still paint, no spectrum
fresh("dot"); TEST.posts = []; buffers("m", "d", "nope"); FX.setMeta({ mainL: -30 }); FX.setSpec({}); frame();
check(TEST.posts.filter(function (x) { return x.indexOf("smoothSpace: buffers() failed") === 0; }).length === 1, "unknown view buffer: one error line");
check(hueLine().length === 0 && texts().indexOf("1k") >= 0, "without the view buffer no spectrum, grid stays");
// silence: no white line
fresh("dot"); bind(); FX.setMeta({}); FX.setSpec({ silence: true }); frame();
check(!whiteRef() && hueLine().length === 1, "silence: outline only, no reference line");

// system clock set back by 60 s between two polls: only finite values are drawn, then the repaints stop
fresh("dot"); bind(); FX.setMeta({ mainL: -30, mainR: -30, scL: -20 }); FX.setSpec({ peak: 30, cut: 7 }); frame();
FX.setSpec({ peak: 30, cut: 7, level: -6 }); clock -= 60000; frame();   // quieter: the columns have to move
// notFinite(): recorded drawing commands holding NaN or Infinity
function notFinite() { return mgraphics.cmds.filter(function (c) { return /NaN|Infinity/.test(c); }); }
check(hueLine().length >= 1 && violetStroke() && cmds("line_to ").length > 360, "clock back: spectrum drawn");
check(!notFinite().length, "clock back: " + notFinite().length + " non-finite commands, first " + String(notFinite()[0]).substr(0, 80));
for (var i = 0; i < 100; i++) frame();
var rb = TEST.nRedraw; bang(); bang();
check(TEST.nRedraw === rb, "clock back: no endless repaint");
frame(); check(hueLine().length >= 1 && !notFinite().length, "clock back: settled picture finite");
clock += 60000;

// ---------------- hidden view: Max keeps sending bang but never calls paint()
// tick(): one poll as Max runs a visible view: paint() follows only a requested redraw. true = one was requested
function tick() { var n = TEST.nRedraw; bang(); if (TEST.nRedraw === n) return false; paint(); return true; }
// mutes(): the outlet 3 messages recorded so far
function mutes() { return TEST.out.filter(function (s) { return s.indexOf("3 ") === 0; }).join("|"); }
// peeksOf(fn): number of buffer reads made by fn
function peeksOf(fn) { var n = TEST.nPeek; fn(); return TEST.nPeek - n; }
// changing(k): new display data for poll k, then poll
function changing(k) { FX.setSpec({ peak: 30, cut: k % 2 ? 3 : 7 }); bang(); }
// shown(level): a freshly loaded, painted view with main input `level` dB and steady data, nothing outstanding
function shown(level) {
    fresh("dot"); bind(); FX.setMeta({ mainL: level, mainR: level }); FX.setSpec({ peak: 30 });
    frame();
    for (var k = 0; k < 200; k++) tick();
    for (k = 0; k < 31 && !tick(); k++) {}    // stop right after a probe redraw was painted
    TEST.out = [];
}

// visible, data changing: every poll reads, nothing is muted
shown(-30);
var silentPolls = 0;
for (i = 0; i < 100; i++) if (!peeksOf(function () { changing(i); paint(); })) silentPolls++;
check(silentPolls === 0 && mutes() === "", "visible: " + silentPolls + " polls without a read, mute: " + mutes());

// hidden, data changing: muted after 8 unanswered polls, then no reads
shown(-30);
changing(1);                                   // asks for a redraw that is never painted
var early = 0;
for (i = 0; i < 7; i++) if (peeksOf(function () { changing(i); })) early++;
check(early === 7 && mutes() === "", "hidden: 7 unanswered polls still read (" + early + "), mute: " + mutes());
check(peeksOf(function () { changing(0); }) === 0 && mutes() === "3 mute 1", "hidden: the 8th unanswered poll mutes and reads nothing: " + mutes());
var hiddenPeeks = peeksOf(function () { for (var k = 0; k < 300; k++) changing(k); });
check(hiddenPeeks === 0 && mutes() === "3 mute 1", "hidden: " + hiddenPeeks + " reads, mute: " + mutes());

// visible, unchanged data: only the probe redraw, once per 30 polls
shown(-30);
var asks = [];
for (i = 1; i <= 300; i++) if (tick()) asks.push(i);
check(asks.join() === "30,60,90,120,150,180,210,240,270,300", "unchanged data: probe redraws at polls " + asks.join());
check(mutes() === "", "unchanged data, visible: mute " + mutes());

// unchanged data, hidden: the probe redraw goes unanswered; it is repeated while hidden
shown(-30);
for (i = 1; i <= 37; i++) bang();
check(mutes() === "", "silent and hidden: not before poll 38: " + mutes());
bang();
check(mutes() === "3 mute 1", "silent and hidden: muted at poll 38: " + mutes());
var probes = TEST.nRedraw;
for (i = 0; i < 300; i++) bang();
check(TEST.nRedraw - probes === 10 && mutes() === "3 mute 1", "hidden: " + (TEST.nRedraw - probes) + " probe redraws in 300 polls");

// shown again: Max paints at once, the next poll unmutes, reads and draws the new data
shown(-30);
onidle(lx(670), 60); frame();
check(/dB  cut 0\.0 dB/.test(texts().join("|")), "before hiding: " + texts().join("|"));
for (i = 0; i < 60; i++) bang();
for (var b = 27; b <= 31; b++) TEST.store.d.d[1][b] = 5;
check(peeksOf(function () { bang(); }) === 0, "hidden: new data is not read");
TEST.out = []; paint();
check(peeksOf(paint) === 0 && mutes() === "", "paint() sends nothing and reads nothing: " + mutes());
var asksBefore = TEST.nRedraw, resumed = peeksOf(bang);
check(mutes() === "3 mute 0" && resumed > 0 && TEST.nRedraw === asksBefore + 1, "resume: mute " + mutes() + ", reads " + resumed + ", redraws " + (TEST.nRedraw - asksBefore));
mgraphics.cmds = []; paint();
check(/dB  cut 5\.0 dB/.test(texts().join("|")), "resume: new data drawn: " + texts().join("|"));
onidleout(); paint();
for (i = 0; i < 100; i++) tick();
check(mutes() === "3 mute 0", "resume: unmuted once: " + mutes());

// long hidden, input level -30 -> -20 dB: the display gain is settled at once, target -12 - (-20) = 8 dB (was 18)
shown(-30);
for (i = 0; i < 60; i++) bang();
FX.setMeta({ mainL: -20, mainR: -20 }); clock += 60000;
paint(); bang(); mgraphics.cmds = []; paint();
check(texts().indexOf("Auto +8 dB") >= 0, "resume: gain settled: " + texts().join("|"));

// ---------------- sample rate (meta frame 4) and width
// run(): enough frames for the columns to settle
function run() { for (var i = 0; i < 100; i++) frame(); }
// path(end): the points of the last path before command number `end`
function path(end) {
    var pts = [];
    for (var i = end - 1; i >= 0; i--) {
        var c = mgraphics.cmds[i].split(" ");
        if (c[0] === "move_to" || c[0] === "line_to") pts.push([Number(c[1]), Number(c[2])]);
        else if (c[0] !== "close_path" || pts.length) break;
    }
    return pts.reverse();
}
// outline(): the input outline, the path under the hue gradient
function outline() { return path(mgraphics.cmds.indexOf(hueLine()[0])); }
// reference(): the white reference line
function reference() { return path(mgraphics.cmds.indexOf("set_source_rgba 1 1 1 0.4")); }
// highest(pts): x of the highest point (smallest y)
function highest(pts) { var b = [NaN, Infinity]; pts.forEach(function (p) { if (p[1] < b[1]) b = p; }); return b[0]; }
// areaPeak(violet): x of the deepest column of the Space area (violet) or the Smooth area (hues)
function areaPeak(violet) {
    var best = NaN, depth = 0;
    mgraphics.cmds.forEach(function (c, i) {
        if (mgraphics.cmds[i + 1] !== "fill" || c.indexOf("set_source ") !== 0 || (c.indexOf(",0.72549,0.635294,0.901961,") >= 0) !== violet) return;
        var p = path(i), n = p.length / 2;          // top left to right, then bottom right to left
        for (var k = 0; k < n; k++) { var d = p[p.length - 1 - k][1] - p[k][1]; if (d > depth) { depth = d; best = p[k][0]; } }
    });
    return best;
}
var bandF = function (i) { return 20 * Math.pow(1000, (i + 0.5) / 60); };     // centre of fixture band i
// feed(sr, band): engine data at rate sr: resonance with Smooth cut at `band`, main input at -30 dB
function feed(sr, band) {
    FX.setMeta({ mainL: -30, mainR: -30, sr: sr });
    FX.setSpec({ peak: band, cut: 7, sr: sr });
}
// feedSpace(sr, band): Space cut at `band` with a reference bell there
function feedSpace(sr, band) {
    FX.setMeta({ mainL: -30, mainR: -30, scL: -20, sr: sr });
    FX.setSpec({ space: band, sr: sr });
    for (var k = 1; k < 1025; k++) { var o = Math.log(k * sr / 2048 / bandF(band)) / Math.LN2 / 0.15; TEST.store.d.d[0][k] += 8 * Math.exp(-0.5 * o * o); }
}
// near(x, band, w, msg): x is within 2.5 px of the band centre at width w
function near(x, band, w, msg) {
    var want = 8 + Math.log(bandF(band) / 20) / Math.log(1000) * (w - 16);
    check(Math.abs(x - want) <= 2.5, msg + ": x " + x + " != " + want);
}
// shows(band, w, msg): resonance and Smooth cut are drawn at `band`
function shows(band, w, msg) {
    run();
    near(highest(outline().filter(function (p) { return Math.abs(p[0] - lx(bandF(band)) * w / 360) < 40; })), band, w, msg + ": resonance");
    near(areaPeak(false), band, w, msg + ": Smooth cut");
}
// showsSpace(band, w, msg): Space cut and reference bell are drawn at `band`
function showsSpace(band, w, msg) {
    run();
    near(areaPeak(true), band, w, msg + ": Space cut");
    near(highest(reference().filter(function (p) { return Math.abs(p[0] - lx(bandF(band)) * w / 360) < 30; })), band, w, msg + ": reference line");
}
[44100, 96000].forEach(function (sr) {
    fresh("dot"); bind(); feed(sr, 40); shows(40, 360, sr + " Hz");
    feedSpace(sr, 40); showsSpace(40, 360, sr + " Hz");
});
// change while running, same width
fresh("dot"); bind(); feed(48000, 40); shows(40, 360, "48 kHz");
feed(96000, 40); shows(40, 360, "48 -> 96 kHz");
feedSpace(96000, 35); showsSpace(35, 360, "96 kHz, Space");
feedSpace(44100, 35); showsSpace(35, 360, "96 -> 44.1 kHz, Space");
feed(96000, 40); shows(40, 360, "44.1 -> 96 kHz");
// rate 0 = the engine has not written it: the last valid rate stays
feed(96000, 30); TEST.store.m.d[0][4] = 0; shows(30, 360, "rate 0 after 96 kHz");
// width change while running
mgraphics.size = [540, 125]; shows(30, 540, "width 540");
feedSpace(96000, 35); TEST.store.m.d[0][4] = 0; showsSpace(35, 540, "width 540, Space");
mgraphics.size = [360, 125]; showsSpace(35, 360, "width back to 360");
// rate 0 from the start: the default 48 kHz
fresh("dot"); bind(); feed(48000, 40); TEST.store.m.d[0][4] = 0; shows(40, 360, "rate 0 from the start");

// pointer dragged and hovering outside the view: the readout shows the cut of the edge column, paint() does not throw
fresh("dot"); bind(); FX.setMeta({ mainL: -30, mainR: -30 }); FX.setSpec({}); TEST.store.d.d[1].fill(5); run();
[[-40, 60], [400, 60], [100000, 60], [-100000, -50], [180, 500], [-1, -1], [360, 125]].forEach(function (p) {
    [["onidle", onidle], ["ondrag", function (x, y) { ondrag(x, y, 1); }], ["release", function (x, y) { ondrag(x, y, 0); }]].forEach(function (h) {
        var msg = h[0] + " at " + p.join(",");
        try {
            h[1](p[0], p[1]); frame();
            check(texts().some(function (s) { return /cut 5\.0 dB$/.test(s); }), msg + ": readout: " + texts().join("|"));
        } catch (e) { check(false, msg + " threw " + e); }
    });
});
onidleout();

// the sidechain channel of the view buffer is read only while the sidechain sounds (one peek per poll saved)
fresh("dot"); bind();
var viewPeeks = [], realPeek = bufView.peek;
bufView.peek = function (ch, start, count) { viewPeeks.push(ch); return realPeek(ch, start, count); };
function viewRead() { viewPeeks = []; frame(); return viewPeeks.join(); }
FX.setMeta({ mainL: -30, mainR: -30 });
check(viewRead() === "1" && viewRead() === "1", "silent sidechain: main channel only, got " + viewPeeks.join());
FX.setMeta({ mainL: -30, mainR: -30, scL: -20 });
check(viewRead() === "2,1" || viewPeeks.join() === "1,2", "sidechain sounds: both channels read, got " + viewPeeks.join());
FX.setMeta({ mainL: -30, mainR: -30 });
check(viewRead() === "1", "silent again: no sidechain read, got " + viewPeeks.join());

// ---------------- selection limits, presses and releases, highlight, chip hit area, readout at the edges
// litLines(): number of highlighted (white, opaque) lines in the last picture
function litLines() { return mgraphics.cmds.filter(function (c) { return c === "set_source_rgba 1 1 1 1"; }).length; }
fresh("dot"); bind();
// no data yet: no chip on screen, so its left edge is plain display
TEST.annot = []; onidle(24, 17);
check(TEST.annot.length === 1 && /^Spectrum display/.test(TEST.annot[0]), "no chip before data: " + TEST.annot.join("|"));
onidleout(); FX.setMeta({ mainL: -30, mainR: -30 }); FX.setSpec({ peak: 30, cut: 7 }); frame();
// a selNode outside 1..6 lands on the first / last node
TEST.out = []; selNode(9); onkeydown(127, 127, 1, 0, 0);
check(sent() === "n6On 0", "selNode 9 selects node 6");
selNode(0); onkeydown(127, 127, 1, 0, 0);
check(sent() === "n1On 0", "selNode 0 selects node 1");
echo("n1On", 1); echo("n6On", 1);
// a release is no click, and a drag after the release moves nothing
onclick(lx(16000), ay(0), 0, 0, 0, 0, 0, 0);
check(sent() === "", "onclick without button does nothing");
onclick(lx(16000), ay(0), 1, 0, 0, 0, 0, 0); ondrag(lx(16000), ay(0), 0); sent();
ondrag(lx(5000), 30, 1);
check(sent() === "", "drag after release sends nothing");
// range line highlight: on press, gone when the mouse leaves or after a double-click
onidleout(); echo("rangeLoHz", 100); frame();
check(litLines() === 0, "no highlight at rest");
onclick(lx(100), 80, 1, 0, 0, 0, 0, 0); frame();
check(litLines() === 1, "pressed range line is highlighted");
ondrag(lx(100), 80, 0); onidle(lx(100), 80); onidleout(); frame();
check(litLines() === 0, "highlight gone after the mouse left");
onidle(lx(100), 80); frame(); check(litLines() === 1, "hovered again");
ondblclick(lx(100), 80, 1, 0, 0, 0, 0, 0); frame();
check(litLines() === 0, "highlight gone after the reset");
// the chip reacts over its own width only
TEST.annot = []; onidle(40, 17); onidle(100, 17);
check(/gain/i.test(TEST.annot[0]) && /^Spectrum display/.test(TEST.annot[1]), "right of the chip is plain display: " + TEST.annot.join("|"));
// freqAt(x): frequency and note of the pointer readout at column x
function freqAt(x) { onidle(x, 60); frame(); return texts().filter(function (s) { return / dB  cut /.test(s); }).join().replace(/  -?[\d.]+ dB.*/, ""); }
check(freqAt(0) === freqAt(lx(20)) && freqAt(360) === freqAt(lx(20000)), "readout stops at 20 Hz / 20 kHz: " + freqAt(0) + " | " + freqAt(360));
onidleout();
// a curve colour too dark for the canvas keeps the fallback
messagename = "live_value_arc"; anything(0.05, 0.05, 0.05, 1); frame();
check(!cmds("set_source_rgba 0.05 0.05 0.05").length && cmds("set_source_rgba 0.31 0.765 0.851").length > 0, "dark curve colour not used");

// loader failure
fresh("none");
check(modulesOk === false, "none: modulesOk false");
var errs = TEST.posts.filter(function (p) { return p.indexOf("smoothSpace: could not load module") === 0; });
check(errs.length === NMOD && !TEST.posts.some(function (p) { return p.indexOf("modules loaded via") >= 0; }), "none: error lines " + errs.length);
frame();
check(texts().some(function (s) { return s.indexOf("module load failed") >= 0; }), "red hint painted");
check(has("set_source_rgba 0 0 0 1"), "no colour module: hint on black");
// one other module missing: the hint sits on the canvas colour
var realRequire = require;
require = function (n) { if (n.indexOf("edit.js") >= 0) throw new Error("gone"); return realRequire(n); };
fresh("dot"); frame();
require = realRequire;
check(modulesOk === false && has("set_source_rgba 0.118 0.118 0.118 1") && !has("set_source_rgba 0 0 0 1"), "hint on the canvas colour");

if (fails.length) { print("MAIN VIEW TEST FAILED: " + fails.join("; ")); quit(1); }
print("MAIN VIEW TEST OK (" + nChecks + " checks)");
