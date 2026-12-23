/*
 regression.js  --  golden-snapshot regression run for the device's v8ui view (main_view.js)

 WHAT   Drives main_view.js through scripted scenarios using only its PUBLIC interface (the Max messages buffers /
        theme / bang, the mouse handlers onidle / onidleout / ondrag, paint(), onresize()) and records, per frame, a
        hash of every drawing command plus all Console lines, the drawn text and the outlet messages. Prints one JSON
        document; tools/run_tests.py compares it with test/golden/regression.json. Because only the public interface
        is used, the same scenarios run before and after internal refactors.
 WHY    A refactor must be invisible: identical commands = identical picture.
 SCENARIOS
   unbound          paint before buffers() (grid, curve, handles; no spectrum)
   silence          bound, levels at the floor, then repeated polls
   plain            spectrum without any cut
   smooth_cut       one resonance with a Smooth cut, then Mix 50 %, then size 212 x 100 and back
   boost            negative Smooth (lifted dip)
   space_cut        sidechain routed with a violet Space cut on top of a Smooth cut
   output_view      output view: outline of input - reduction + output gain only
   delta            the same data with Delta on (outline of the removed signal only)
   analyze_off      no spectrum or cut colours, curve / range lines / handles stay
   range            Range Low / High narrowed (dimmed outside, line labels)
   selected_node    three On nodes, node 2 selected, then node 2 Off
   quiet_auto       quiet input: display gain chip and lifted spectrum, gain moving over several polls
   hover            pointer readout, info icon hover / click / update dot, mouse leaves
   edit_hover       pointer on a handle, then on a range line (highlight)
   edit_drag        press on a handle and drag it, frames before and after the release
   narrow_cut       a cut in one bin of the display buffer
   theme            theme request (token names on outlet 0), replies change colours, a dark foreground is ignored
   unknown_buffer   buffers() with a buffer that does not exist (one Console error line, paint still works)
 Extra mode "none" (no module can be found): every message and paint must still run without an exception; the Console
 gets one "could not load module" line per module and no success line.
 Usage: jsc mocks.js fixtures.js regression.js -- <deviceRoot> [requireMode]
*/

var ENTRY = "main_view.js";
var RESULTS = {};
var LOADER = {};         // distinct "modules loaded via ..." Console lines seen (not part of the golden)
var cur = null;          // current scenario record

// begin(): fresh buffers + a freshly loaded entry file, size 420 x 169
function begin() {
    FX.reset();
    TEST.cache = {}; TEST.reqLog = []; TEST.posts = [];
    TEST.nStrokes = 0; TEST.nBlits = 0; TEST.colors = {}; TEST.out = [];
    TEST.nRedraw = 0; TEST.nPatterns = 0;
    clock = 1000000;
    mgraphics.size = [360, 133];
    mgraphics.cmds = [];
    cur = { frames: [], texts: [] };
    DEBUG_ON = true;   // goldens include the informational Console lines
    load(TEST.root + ENTRY);
}

var clock = 1000000;     // ms, advanced by the scenarios that need time to pass
Date.now = function () { return clock; };

// bind(): send the buffers message (as the patch does at loadbang)
function bind() { buffers("m", "d", "v"); }

// echo(name, v): a parameter echo as Max delivers it
function echo(name, v) { messagename = name; anything(v); }

// frame(meta, spec): publish meta / spec values (if given), poll once, paint once, record the frame
function frame(meta, spec) {
    if (meta) FX.setMeta(meta);
    if (spec) FX.setSpec(spec);
    bang();
    mgraphics.cmds = [];
    paint();
    var c = mgraphics.cmds;
    cur.frames.push({ n: c.length, h: hashStr(c.join("\n")) });
    cur.texts.push(c.filter(function (l) { return l.indexOf("show_text ") === 0; }).map(function (l) { return l.substr(10); }));
}

// finish(name): store the scenario result with summary counters
function finish(name) {
    // the module-loader info line is checked separately by the runner (not part of the golden)
    var posts = TEST.posts.filter(function (p) {
        if (p.indexOf(": modules loaded via") > 0) { LOADER[p] = 1; return false; }
        return true;
    });
    RESULTS[name] = {
        frames: cur.frames, texts: cur.texts, posts: posts,
        strokes: TEST.nStrokes, blits: TEST.nBlits, colors: Object.keys(TEST.colors).length, surfaces: TEST.surfaces
    };
    if (TEST.out.length) RESULTS[name].out = TEST.out.slice();
    if (cur.redraws !== undefined) RESULTS[name].redraws = cur.redraws;
}

// run(name, fn): execute a scenario; an exception is recorded as the result (shows up as a diff)
function run(name, fn) {
    try { fn(); finish(name); }
    catch (e) { RESULTS[name] = { error: String(e) + " " + (e && e.stack ? String(e.stack).split("\n")[0] : "") }; }
}

// Loader failure check (require mode "none": no module can be found): every message and paint must still run
// without an exception; the Console gets one "could not load module" line per module.
if (TEST.reqMode === "none") {
    var failRes = { error: null };
    try {
        begin(); bind(); frame(); frame();
        onidle(5, 5); messagename = "live_value_arc"; anything(1, 0, 0, 1); theme(); echo("mixAmt", 0.5); selNode(2); analyzeOn(0); updateDot(1); frame();
        onidleout(); bang(); onresize(360, 133); ondrag(9, 9, 1); onclick(350, 8, 1); frame();
        failRes.frames = cur.frames.length; failRes.posts = TEST.posts.slice();
    } catch (e) { failRes.error = String(e); }
    print("@@RESULT@@" + JSON.stringify({ mode: "none", loaderFail: failRes }));
    quit();
}

var LOUD = { mainL: -20, mainR: -22 };
var PEAK = { peak: 30, cut: 7 };

run("unbound", function () {
    begin();
    frame(); frame();
    onidle(100, 50); frame();
});

run("silence", function () {
    begin(); bind();
    frame({}, { silence: true }); frame(); frame();
    cur.redraws = TEST.nRedraw;
});

run("plain", function () {
    begin(); bind();
    frame(LOUD, {});
});

run("smooth_cut", function () {
    begin(); bind();
    frame(LOUD, PEAK);
    echo("mixAmt", 0.5); frame();
    mgraphics.size = [212, 100]; onresize(212, 100); frame();
    mgraphics.size = [360, 133]; onresize(360, 133); frame();
});

run("boost", function () {
    begin(); bind();
    frame(LOUD, { boost: 20 });
});

run("space_cut", function () {
    begin(); bind();
    echo("spaceAmt", 0.8);
    frame({ mainL: -20, scL: -14 }, { peak: 30, cut: 5, space: 24 });
});

run("output_view", function () {
    begin(); bind();
    viewOut(1); echo("outGainDb", 3);
    frame({ mainL: -20, scL: -14 }, { peak: 30, cut: 7, space: 24 });
});

run("delta", function () {
    begin(); bind();
    echo("deltaOn", 1); echo("spaceAmt", 0.8);
    frame({ mainL: -20, scL: -14 }, { peak: 30, cut: 7, space: 24 });
});

run("analyze_off", function () {
    begin(); bind();
    analyzeOn(0);
    frame(LOUD, PEAK);
});

run("range", function () {
    begin(); bind();
    echo("rangeLoHz", 80); echo("rangeHiHz", 9000);
    frame(LOUD, PEAK);
});

run("selected_node", function () {
    begin(); bind();
    echo("n2On", 1); echo("n2Freq", 1180); echo("n2Amt", 0.6); selNode(2);
    frame(LOUD, PEAK);
    echo("n2On", 0); frame();
});

run("quiet_auto", function () {
    begin(); bind();
    frame({ mainL: -44, mainR: -46 }, { level: -24, peak: 30, cut: 7 });
    for (var i = 0; i < 4; i++) { clock += 500; frame({ mainL: -34, mainR: -34 }); }
});

run("hover", function () {
    begin(); bind();
    frame(LOUD, PEAK);
    onidle(180, 60); frame();
    onidle(352, 8); frame();            // over the info icon
    onclick(352, 8, 1);
    updateDot(1); frame();
    onidleout(); frame();
});

run("edit_hover", function () {
    begin(); bind();
    echo("rangeLoHz", 100);
    frame(LOUD, PEAK);
    onidle(350, 10); frame();            // corner: the icon
    onidle(8 + Math.log(16000 / 20) / Math.log(1000) * 344, 115); frame();       // handle of node 6
    onidle(8 + Math.log(5) / Math.log(1000) * 344, 70); frame();                 // Range Low line
});

run("edit_drag", function () {
    begin(); bind();
    frame(LOUD, PEAK);
    onclick(8 + Math.log(3) / Math.log(1000) * 344, 115, 1, 0, 0, 0, 0, 0); frame();    // node 1 (60 Hz, -100 %)
    ondrag(200, 40, 1); frame();
    ondrag(200, 40, 0); frame();
});

run("narrow_cut", function () {
    begin();
    bind();
    frame(LOUD, {});
    TEST.store.d.d[1][213] = 8; frame();
});

run("theme", function () {
    begin(); bind();
    theme();
    messagename = "live_value_arc"; anything(0.1, 0.9, 0.9, 1);
    messagename = "live_control_selection"; anything(0.9, 0.9, 0.1, 1);
    messagename = "live_control_fg"; anything(0.05, 0.05, 0.05, 1);      // unreadable on the canvas: fallback stays
    frame(LOUD, PEAK);
});

run("unknown_buffer", function () {
    begin();
    buffers("nope", "d", "v");
    frame(); frame();
});

print("@@RESULT@@" + JSON.stringify({ mode: TEST.reqMode, loader: Object.keys(LOADER), results: RESULTS }));
