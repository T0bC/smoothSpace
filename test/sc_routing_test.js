// sc_routing_test.js - jsc test for sc_routing.js
// What: runs sc_routing.js against a mock LiveAPI / Task whose Device I/O data is the Live API probe
//       result of 2026-11-17 (2 audio inputs, 1 audio output) and checks the menus, the routing
//       writes, the number of LiveAPI objects / name reads, observer handling and the refresh Task.
// Why:  the routing code cannot run outside Live; this guards the safety rules (main input /
//       output never touched), the menu protocol, the set-form fallback and the main-thread cost.
// Run:  jsc test/sc_routing_test.js -- <project root>   (tools/run_tests.py does this)
// Prints "SC ROUTING TEST OK" on success, throws on the first failure.

var ROOT = arguments[0] || ".";

// ---- mock Live data ----
var DEVICE = 26, MASTER = 300;
var AUDIO_CHANNELS = [["Pre FX", 50], ["Post FX", 51], ["Post Mixer", 52]];

// mkList(pairs): [[name, id], ...] -> [{display_name, identifier}, ...]
function mkList(pairs) {
    var out = [];
    for (var i = 0; i < pairs.length; i++) out.push({ display_name: pairs[i][0], identifier: pairs[i][1] });
    return out;
}

var TRACKS, RETURNS, NAMES, IO;
var writes, posts, outs, OBS, TASKS;
var made = 0, nameReads = 0;   // LiveAPI constructions / "name" reads of tracks, returns, master
var parentReads = 0;          // reads of canonical_parent (the script needs none)
var FAIL_NAMES = false;        // true: every "name" read throws
var ECHO = false;              // true: a live.menu outputs a value from inside _parameter_range
var THROW_FILL = false;        // true: the next _parameter_range outlet call throws
var AUDIO_INPUTS = [28, 29];   // ids of the device's audio inputs (main, sidechain)
var REFUSE = null;             // "throw": every set() throws; "ignore": set() does nothing
var tried = [];                // set forms attempted, in order
var mainIo = 0;                // reads / writes of the main input or output (the script catches the throw)

// audioTypes(): the sidechain's available_routing_types (display names are changed by the tests).
function audioTypes() {
    return mkList([["Ext. In", 1], ["Aviate", 19], ["Kick", 34], ["Bass", 35], ["4-Audio", 40], ["9-Pad", 41],
                   ["A-Ambience Medium", 16], ["Main", 17], ["No Input", 18]]);
}

// world(): a fresh mock set: audio tracks, one MIDI track with an instrument ("9-Pad"), one return,
// the device sits on track "Bass".
function world() {
    TRACKS = [101, 102, 103, 104, 105];
    RETURNS = [201];
    NAMES = { 101: "Aviate", 102: "Kick", 103: "Bass", 104: "4-Audio", 105: "9-Pad", 201: "Ambience Medium", 300: "Main" };
    var none = { display_name: "No Input", identifier: 18 };
    IO = {
        27: { kind: "audio_out" },
        28: { kind: "audio_main" },
        29: { kind: "audio_sc", types: audioTypes(), type: none, chans: mkList([["", 0]]), chan: { display_name: "", identifier: 0 } }
    };
}

// LiveAPI mock: new LiveAPI(path) or new LiveAPI(callback, path). Setting `property` to a name fires
// the callback once (as Live does); a cleared property or id 0 never calls back.
function LiveAPI(a, b) {
    var path = typeof a === "function" ? b : a;
    made++;
    this.path = path;
    this.cb = typeof a === "function" ? a : null;
    this.id = path === "this_device" ? DEVICE : path === "live_set" ? 1 : path === "live_set master_track" ? MASTER : parseInt(String(path).replace("id ", ""), 10);
    this.prop = "";
    if (this.cb) OBS.push(this);
}
Object.defineProperty(LiveAPI.prototype, "property", {
    get: function () { return this.prop; },
    set: function (v) { this.prop = v; if (v && this.id !== 0 && this.cb) this.cb([v]); }
});
LiveAPI.prototype.get = function (prop) {
    var i, a = [];
    if (this.path === "live_set") {
        var ids = prop === "tracks" ? TRACKS : prop === "return_tracks" ? RETURNS : null;
        if (!ids) throw new Error("unexpected live_set prop " + prop);
        for (i = 0; i < ids.length; i++) a.push("id", ids[i]);
        return a;
    }
    if (prop === "name") {
        nameReads++;
        if (FAIL_NAMES) throw new Error("names gone");
        return [NAMES[this.id]];
    }
    if (prop === "canonical_parent") parentReads++;
    if (this.id === DEVICE) {
        if (prop === "audio_inputs") {
            for (i = 0; i < AUDIO_INPUTS.length; i++) a.push("id", AUDIO_INPUTS[i]);
            return a;
        }
        if (prop === "audio_outputs") return ["id", 27];
        throw new Error("unexpected device prop " + prop);
    }
    var o = IO[this.id];
    if (o.kind === "audio_main" || o.kind === "audio_out") { mainIo++; throw new Error("MAIN I/O READ: " + this.id); }
    var v = { available_routing_types: o.types, routing_type: o.type,
              available_routing_channels: o.chans, routing_channel: o.chan }[prop];
    var d = {}; d[prop] = v;
    return [JSON.stringify(d)];
};
// set(): the mock Live accepts only JSON-string dicts (exercises the fallback).
LiveAPI.prototype.set = function (prop, a, b) {
    var o = IO[this.id];
    if (!o || o.kind === "audio_main" || o.kind === "audio_out") { mainIo++; throw new Error("MAIN I/O WRITE: " + this.id); }
    tried.push(typeof a !== "string" ? "object" : b === undefined ? "json" : "key-value");
    if (REFUSE === "throw") throw new Error("refused");
    if (REFUSE === "ignore") return;
    if (typeof a !== "string" || b !== undefined) throw new Error("bad form");
    var ident = JSON.parse(a).identifier, i;
    if (prop === "routing_type") {
        for (i = 0; i < o.types.length; i++) if (o.types[i].identifier === ident) o.type = o.types[i];
        o.chans = mkList(AUDIO_CHANNELS);   // choosing a track gives it real channels (as Live does)
        o.chan = o.chans[1];
    } else if (prop === "routing_channel") {
        for (i = 0; i < o.chans.length; i++) if (o.chans[i].identifier === ident) o.chan = o.chans[i];
    }
    writes.push([this.id, prop, ident]);
};

// Task mock: schedule / cancel only record; run() executes a pending task.
function Task(fn, obj) { this.fn = fn; this.obj = obj; this.pending = false; this.ms = null; this.scheduled = 0; TASKS.push(this); }
Task.prototype.schedule = function (ms) { this.pending = true; this.ms = ms; this.scheduled++; };
Task.prototype.cancel = function () { this.pending = false; };
Task.prototype.run = function () { this.pending = false; this.fn.call(this.obj); };

// ---- Max globals ----
function post(s) { posts.push(String(s)); }
// outlet(n, ...): _parameter_range is recorded as "R:<item>|<item>" (items stay separate atoms), others joined by space.
function outlet(n) {
    var a = Array.prototype.slice.call(arguments, 1);
    var range = a[0] === "_parameter_range";
    if (range && THROW_FILL) { THROW_FILL = false; throw new Error("outlet failed"); }
    outs[n].push(range ? "R:" + a.slice(1).join("|") : a.join(" "));
    if (range && ECHO) { if (n === 0) type(0); else channel(0); }
}

var DEBUG_ON = true;
var autowatch, inlets, outlets;   // Max js object properties (strict mode needs them to exist)

// clearLog(): forget the recorded output, writes, posts and counters.
function clearLog() { outs = [[], [], []]; writes = []; posts = []; made = 0; nameReads = 0; }
// fresh(setup): new mock set and a newly loaded script; setup() changes the set before bang.
function fresh(setup) {
    world(); OBS = []; TASKS = []; ECHO = false; THROW_FILL = false; FAIL_NAMES = false;
    AUDIO_INPUTS = [28, 29]; REFUSE = null; tried = []; mainIo = 0;
    clearLog();
    load(ROOT + "/sc_routing.js");
    if (setup) setup();
    bang();
}

// check(cond, msg): throw with msg if cond is false.
function check(cond, msg) { if (!cond) throw new Error("FAIL: " + msg + "\n outs0=" + JSON.stringify(outs[0]) + "\n outs1=" + JSON.stringify(outs[1]) + "\n posts=" + JSON.stringify(posts)); }
// liveObs(): observers that can still call back.
function liveObs() { return OBS.filter(function (o) { return o.prop !== "" && o.id !== 0; }); }
// fire(prop): Live reports a change of a property to the observers watching it.
function fire(prop) {
    var l = liveObs();
    for (var i = 0; i < l.length; i++) if (l[i].prop === prop) l[i].cb([prop]);
}
// flush(): run the pending tasks.
function flush() { for (var i = 0; i < TASKS.length; i++) if (TASKS[i].pending) TASKS[i].run(); }
// change(prop): a notification followed by its refresh.
function change(prop) { fire(prop || "available_routing_types"); flush(); }
// pendingTasks() / schedules(): number of pending tasks / of all schedule() calls.
function pendingTasks() { return TASKS.filter(function (t) { return t.pending; }).length; }
function schedules() { return TASKS.reduce(function (s, t) { return s + t.scheduled; }, 0); }
// lastMenu(n): the items and selection of live.menu n after the last _parameter_range.
function lastMenu(n) {
    var o = outs[n], items = [], sel = null;
    for (var i = 0; i < o.length; i++) {
        if (o[i].indexOf("R:") === 0) items = o[i].slice(2).split("|");
        if (o[i].indexOf("set ") === 0) sel = parseInt(o[i].slice(4), 10);
    }
    return { items: items, sel: sel };
}
// from(): the From items as one string.
function from() { return lastMenu(0).items.join("|"); }
// scOn(): the last state sent on outlet 2.
function scOn() { return outs[2][outs[2].length - 1]; }

var FULL = "Aviate|Kick|Bass|4-Audio|9-Pad|A-Ambience Medium|Main|No Input";   // From: every track, the own one ("Bass") too
var m, n, i;

// 1. messages before the Live API is ready do nothing
world(); OBS = []; TASKS = []; clearLog();
load(ROOT + "/sc_routing.js");
type(2); channel(0);
check(outs[0].length === 0 && writes.length === 0, "nothing before bang");
check(outlets === 3, "three outlets");

// 2. live.thisdevice -> audio SC list in From, selection No Input, one set of observers
fresh();
check(scOn() === "scOn 0", "No Input at load -> scOn 0, got " + scOn());
check(from() === FULL, "audio types in From (Ext. In hidden), got " + from());
check(lastMenu(0).sel === 7, "No Input selected");
check(liveObs().length === 4 && OBS.length === 4, "4 observers (4 props x 1 Device I/O), got " + OBS.length);
check(pendingTasks() === 0, "init leaves no refresh pending (it refreshes itself)");

// 3. pick Kick -> written to the SIDECHAIN input (id 29) only, menus follow at once
type(1);
check(writes.length === 1 && writes[0][0] === 29 && writes[0][1] === "routing_type" && writes[0][2] === 34, "Kick -> id 29");
check(lastMenu(0).sel === 1, "Kick selected");
check(scOn() === "scOn 1", "a source is chosen -> scOn 1");
check(lastMenu(1).items.join("|") === "Pre FX|Post FX|Post Mixer" && lastMenu(1).sel === 1, "Tap list + Post FX");
check(posts.join("").indexOf("routing set via json form") >= 0, "set form reported once");
channel(0);
check(writes[1][0] === 29 && writes[1][1] === "routing_channel" && writes[1][2] === 50, "Pre FX -> id 29");

// 4. a MIDI track with audio output (an instrument on it) stays selectable
type(4);
check(writes[2][0] === 29 && writes[2][2] === 41 && lastMenu(0).items[lastMenu(0).sel] === "9-Pad", "MIDI track 9-Pad picked -> id 29");
n = writes.length; type(99);
check(writes.length === n, "out-of-range pick ignored");
check(posts.join("").indexOf("could not") < 0 && posts.join("").indexOf("failed") < 0, "no error posts");

// 5. the device's own track is an ordinary entry: listed, picked, written, nothing logged
fresh();
posts = [];
check(lastMenu(0).items[2] === "Bass", "own track listed");
type(2);
check(writes.length === 1 && writes[0][0] === 29 && writes[0][1] === "routing_type" && writes[0][2] === 35, "own track Bass -> identifier 35 to id 29, got " + JSON.stringify(writes));
check(scOn() === "scOn 1", "own track as source -> scOn 1");
check(posts.join("").replace("smoothSpace: routing set via json form\n", "") === "", "no Console line for the own track");
// a saved set that routes from the own track
fresh(function () { IO[29].type = { display_name: "Bass", identifier: 35 }; });
check(lastMenu(0).sel === 2 && from() === FULL, "saved own-track routing shown as selected, got " + lastMenu(0).sel);
check(writes.length === 0 && posts.length === 0, "no write, no Console line at load");
outs[2].length = 0; IO[29].type = { display_name: "No Input", identifier: 18 }; change("routing_type");
check(outs[2].length === 1 && scOn() === "scOn 0", "routing changed in Live back to No Input -> scOn 0");

// 5b. current routing not in the filtered list (a hardware input in an old set): trailing "-" selected, picking it writes nothing
fresh(function () { IO[29].type = { display_name: "Ext. In", identifier: 1 }; });
check(from() === FULL + "|-" && lastMenu(0).sel === 8, "trailing - selected for a hardware input, got " + from() + " / " + lastMenu(0).sel);
var nr = outs[0].length;
type(8);
check(writes.length === 0 && outs[0].length === nr + 1 && outs[0][nr] === "set 8", "pick of trailing - ignored, set re-sent");

// 6. empty list -> placeholder items + set 0; a pick of either is ignored. A live.menu (enum) needs two items to
// show text, with one item Live shows the number 0: no menu ever gets fewer than two.
fresh();
IO[29].types = mkList([]); change();
check(from() === "-|-" && lastMenu(0).sel === 0, "empty list -> two - items and set 0, got " + from());
type(0); type(1);
check(writes.length === 0 && outs[0][outs[0].length - 1] === "set 0", "pick of empty-list - ignored, selection restored");
IO[29].types = audioTypes(); change();

// 7. No Input: Live offers no channel list, or one nameless channel; a single named channel
var CH = "available_routing_channels";
IO[29].chans = mkList([]); IO[29].chan = null; change(CH);
check(lastMenu(1).items.join("|") === "-|-" && lastMenu(1).sel === 0, "no channels: Tap shows -, got " + lastMenu(1).items.join("|"));
channel(1);
check(writes.length === 0, "pick of Tap placeholder writes nothing");
IO[29].chans = [{ display_name: "", identifier: 77 }]; IO[29].chan = IO[29].chans[0]; change(CH);
check(lastMenu(1).items.join("|") === "-|-" && lastMenu(1).sel === 0, "nameless channel: Tap shows -, got " + lastMenu(1).items.join("|"));
IO[29].chans = [{ display_name: "Post Mixer", identifier: 78 }]; IO[29].chan = IO[29].chans[0]; change(CH);
check(lastMenu(1).items.join("|") === "Post Mixer|-" && lastMenu(1).sel === 0, "one channel: second item is a placeholder, got " + lastMenu(1).items.join("|"));
channel(1);
check(writes.length === 0 && outs[1][outs[1].length - 1] === "set 0", "pick of the padding - ignored");

// 8. two tracks with the same name: both listed, a pick writes the picked entry's identifier
fresh(function () {
    NAMES[104] = "Bass"; IO[29].types[4].display_name = "Bass";
});
check(from() === "Aviate|Kick|Bass|Bass|9-Pad|A-Ambience Medium|Main|No Input", "both Bass tracks listed, got " + from());
type(3);
check(writes[0][2] === 40 && lastMenu(0).sel === 3, "second Bass -> identifier 40");
type(2);
check(writes[1][2] === 35 && lastMenu(0).sel === 2, "first Bass -> identifier 35");

// 9. renamed track: listed under the new name
fresh();
NAMES[102] = "Kick 2"; IO[29].types[2].display_name = "Kick 2"; change();
check(from() === FULL.replace("Kick", "Kick 2"), "renamed track listed, got " + from());

// 10. a failing Live API at init still reports "no sidechain"
fresh();
var realGet = LiveAPI.prototype.get;
LiveAPI.prototype.get = function () { throw new Error("gone"); };
outs[2].length = 0; init();
LiveAPI.prototype.get = realGet;
check(outs[2].join() === "scOn 0", "init failure -> scOn 0, got " + outs[2].join());

// 11. cost in a 100-track set. Constructions at load: this_device 1 + sidechain Device I/O 1 + 4 observers
// + live_set 1 + master 1 + 100 tracks + 1 return = 109 (one object per track;
// the device's own track is read like every other one). Name reads of one full pass: 100 tracks + 1 return + master = 102.
fresh(function () {
    var list = [["Ext. In", 1]];
    TRACKS = [];
    for (var t = 0; t < 100; t++) {
        TRACKS.push(1000 + t);
        NAMES[1000 + t] = "T" + t;
        list.push(["T" + t, 2000 + t]);
    }
    list.push(["Main", 17], ["No Input", 18]);
    IO[29].types = mkList(list);
});
check(made === 109, "109 LiveAPI objects at load, got " + made);
check(nameReads === 102, "one full name pass at load, got " + nameReads);
check(lastMenu(0).items.length === 102, "100 tracks + Main + No Input, got " + lastMenu(0).items.length);
made = 0; nameReads = 0; change("routing_type");
check(made === 0 && nameReads === 0, "routing_type notification: 0 objects / 0 name reads, got " + made + " / " + nameReads);
type(1); channel(0);
check(writes.length === 2 && made === 0 && nameReads === 0, "picks: 0 objects / 0 name reads, got " + made + " / " + nameReads);
NAMES[1000] = "Renamed"; IO[29].types[1].display_name = "Renamed"; change();
check(made === 0 && nameReads === 102, "changed types list: one full pass with cached objects, got " + made + " / " + nameReads);
check(lastMenu(0).items[0] === "Renamed", "new name in From");
made = 0; nameReads = 0; bang();
check(made === 4 && nameReads === 102, "second bang: only 4 new observers, one new scan, got " + made + " / " + nameReads);

// 12. several notifications before the Task runs: one scheduled Task, one refresh
fresh();
var before = schedules();
outs[2].length = 0;
fire("available_routing_types"); fire("routing_type"); fire("available_routing_channels"); fire("routing_channel");
check(schedules() === before + 1 && pendingTasks() === 1, "one schedule for four notifications, got " + (schedules() - before));
check(TASKS.filter(function (t) { return t.pending; })[0].ms === 100, "refresh 100 ms later");
check(outs[2].length === 0, "no refresh before the Task runs");
flush();
check(outs[2].length === 1, "one refresh, got " + outs[2].length);
fire("routing_type");
check(schedules() === before + 2 && pendingTasks() === 1, "a notification after the run schedules again");

// 13. three bangs: only 4 observers can still call back, the old ones are fully detached
fresh();
bang(); bang();
check(OBS.length === 12 && liveObs().length === 4, "4 live observers of 12, got " + liveObs().length);
check(OBS.slice(0, 8).every(function (o) { return o.property === "" && o.id === 0; }), "old observers: property \"\" and id 0");
before = schedules(); outs[2].length = 0;
change("routing_type");
check(schedules() === before + 1 && outs[2].length === 1, "one notification = one refresh");

// 14. notifydeleted() with a pending Task: cancelled, no observer left, no output, caches released
fresh();
fire("routing_type");
check(pendingTasks() === 1, "a refresh is pending");
notifydeleted();
check(pendingTasks() === 0, "pending Task cancelled");
check(liveObs().length === 0 && OBS.every(function (o) { return o.property === "" && o.id === 0; }), "no observer left");
clearLog();
change("routing_type"); type(1);
check(outs[0].length + outs[1].length + outs[2].length === 0 && writes.length === 0, "nothing after notifydeleted");
bang();
// this_device 1 + Device I/O 1 + 4 observers + live_set 1 + master 1 + 5 tracks + 1 return = 14
check(made === 14, "cached objects were released: a new bang creates this_device, I/O, 4 observers, live_set, master, 5 tracks, 1 return = 14, got " + made);

// 17. a menu that outputs a value while it is refilled writes nothing
fresh();
type(1);
writes.length = 0; ECHO = true;
IO[29].types.splice(1, 1); IO[29].chans = mkList([["Post FX", 51], ["Post Mixer", 52]]); change();
check(writes.length === 0, "echo while filling: no write, got " + JSON.stringify(writes));
ECHO = false; type(0);
check(writes.length === 1 && writes[0][2] === 34, "picks work after the refill");
// a failing outlet call must not leave the menus locked
THROW_FILL = true; IO[29].types = audioTypes();
try { change(); } catch (e) { /* the mock outlet error */ }
writes.length = 0; type(0);
check(writes.length === 1, "picks work after a failed refill, got " + writes.length);

// 18. names that exist on a plain JS object are ordinary track names
fresh(function () {
    NAMES[104] = "constructor"; NAMES[105] = "__proto__";
    IO[29].types[4].display_name = "constructor"; IO[29].types[5].display_name = "__proto__";
    IO[29].types[0].display_name = "toString";   // a hardware input, no such track
});
check(from() === "Aviate|Kick|Bass|constructor|__proto__|A-Ambience Medium|Main|No Input", "constructor / __proto__ tracks listed, hardware toString hidden, got " + from());
// 19. a failed scan is not cached: the next refresh scans again
fresh(function () { FAIL_NAMES = true; });
check(lastMenu(0).items.indexOf("Ext. In") >= 0, "failed scan: list unfiltered");
FAIL_NAMES = false; change("routing_type");
check(from() === FULL, "retried at the next refresh, got " + from());

// 20. the cached object of a deleted track is dropped
fresh();
TRACKS = [101, 102, 103, 105]; var removed = IO[29].types.splice(4, 1)[0];
made = 0; change();
check(made === 0 && from().indexOf("4-Audio") < 0, "track deleted");
TRACKS = [101, 102, 103, 104, 105]; IO[29].types.splice(4, 0, removed);
change();
check(made === 1 && from() === FULL, "returning id gets a new object, got " + made);

check(parentReads === 0, "no canonical_parent read, got " + parentReads);

// 21. clear: both menus back to the empty state of the patch source (so freezing saves no track names),
// the routing untouched, nothing refills them until the next bang
fresh();
type(1);
fire("available_routing_types");
check(pendingTasks() === 1, "a refresh is pending before clear");
clearLog();
var routed = IO[29].type;
clear();
check(outs[0].join() === "R:-|-,set 0" && outs[1].join() === "R:-|-,set 0", "clear empties both menus, got " + JSON.stringify(outs));
check(outs[2].length === 0, "clear leaves the dimming alone");
check(writes.length === 0 && IO[29].type === routed, "clear writes no routing");
check(pendingTasks() === 0 && liveObs().length === 0, "pending refresh cancelled, observers detached");
clearLog();
change("routing_type"); change("available_routing_types"); flush();
check(outs[0].length + outs[1].length === 0, "later notifications do not refill");
type(1); channel(0);
check(writes.length === 0 && outs[0].length + outs[1].length === 0, "a pick after clear writes no routing");
bang();
check(from() === FULL && lastMenu(0).sel === 1, "bang refills From with the routed source, got " + from() + " / " + lastMenu(0).sel);
check(lastMenu(1).items.join("|") === "Pre FX|Post FX|Post Mixer" && lastMenu(1).sel === 1, "bang refills Tap");
check(writes.length === 0, "refilling writes nothing");
// a menu that outputs while clear() refills it writes nothing
writes.length = 0; ECHO = true; clear(); ECHO = false;
check(writes.length === 0, "echo during clear: no write");

// 22. a device without a sidechain input: one Console line, "-" menus, scOn 0, the main input stays untouched
[[28], []].forEach(function (inputs) {
    var what = inputs.length + " audio input(s): ";
    fresh(function () { AUDIO_INPUTS = inputs; });
    check(posts.join("") === "smoothSpace: no audio sidechain input (audio_inputs count " + inputs.length + ")\n", what + "one line about the missing input");
    check(outs[0].join() === "R:-|-,set 0" && outs[1].join() === "R:-|-,set 0", what + "placeholder menus, got " + JSON.stringify(outs));
    check(outs[2].join() === "scOn 0", what + "scOn 0, got " + outs[2].join());
    type(0); type(1); channel(0); channel(1);
    check(writes.length === 0 && tried.length === 0, what + "picks write nothing");
    check(OBS.length === 0, what + "no observers, got " + OBS.length);
    check(mainIo === 0, what + "main input never read or written, got " + mainIo);
    check(posts.length === 1, what + "no further Console line");
});

// 23. Live refuses every set form (it throws, or silently ignores the set): all forms are tried, one line per
// pick, menus and scOn show the real source, a later pick works. Also after a form has already worked once.
function couldNot() { return posts.filter(function (p) { return p.indexOf("could not set") >= 0; }).length; }
["throw", "ignore"].forEach(function (mode) {
    [false, true].forEach(function (known) {
        var what = mode + (known ? ", form known: " : ": ");
        fresh();
        if (known) { type(1); type(7); }   // Kick and back to No Input
        clearLog(); tried = []; REFUSE = mode;
        type(1);
        check(tried.slice().sort().join() === "json,key-value,object", what + "all three forms tried, got " + tried.join());
        check(couldNot() === 1 && posts.length === 1, what + "one could-not-set line");
        check(writes.length === 0 && lastMenu(0).sel === 7 && outs[0][outs[0].length - 1] === "set 7", what + "From back on No Input");
        check(scOn() === "scOn 0", what + "scOn matches the real source, got " + scOn());
        type(2);
        check(couldNot() === 2 && posts.length === 2, what + "one line per pick");
        REFUSE = null; type(1);
        check(writes.length === 1 && writes[0][2] === 34 && couldNot() === 2, what + "later pick works");
        check(lastMenu(0).sel === 1 && scOn() === "scOn 1", what + "Kick shown");
        // a refused Tap pick and a refused return to No Input keep the chosen source
        clearLog(); REFUSE = mode;
        channel(0);
        check(couldNot() === 1 && lastMenu(1).sel === 1, what + "Tap back on Post FX");
        type(7);
        check(couldNot() === 2 && lastMenu(0).sel === 1 && scOn() === "scOn 1", what + "Kick stays, scOn 1, got " + scOn());
        REFUSE = null;
    });
});

// 24. names of another UI language: without a "No Input" entry the last two entries (Main, No Input) count by
// position; hardware inputs stay hidden and scOn follows the last entry
function german() {
    IO[29].types = mkList([["Ext. Eingang", 1], ["Aviate", 19], ["Kick", 34], ["Bass", 35], ["4-Audio", 40], ["9-Pad", 41],
                           ["A-Ambience Medium", 16], ["Haupt", 17], ["Kein Eingang", 18]]);
    IO[29].type = { display_name: "Kein Eingang", identifier: 18 };
}
var GERMAN = "Aviate|Kick|Bass|4-Audio|9-Pad|A-Ambience Medium|Haupt|Kein Eingang";
fresh(german);
check(from() === GERMAN && lastMenu(0).sel === 7, "localized: Main and No Input listed, hardware hidden, got " + from() + " / " + lastMenu(0).sel);
check(scOn() === "scOn 0", "localized No Input -> scOn 0, got " + scOn());
type(1);
check(writes[0][2] === 34 && scOn() === "scOn 1", "a track -> scOn 1");
type(6);
check(writes[1][2] === 17 && scOn() === "scOn 1", "localized Main is a source");
made = 0; nameReads = 0; type(7);
check(writes[2][2] === 18 && scOn() === "scOn 0", "back to the last entry -> scOn 0, got " + scOn());
check(made === 0 && nameReads === 0, "position rule costs no objects / name reads, got " + made + " / " + nameReads);
// the entry is told apart by identifier: a track of the same name is a source
fresh(function () { german(); NAMES[102] = "Kein Eingang"; IO[29].types[2].display_name = "Kein Eingang"; IO[29].type = IO[29].types[2]; });
check(scOn() === "scOn 1", "a track named like the last entry is a source, got " + scOn());

// 25. a last entry that is a track or return track of the set is never taken for No Input
[["A-Ambience Medium", 16], ["9-Pad", 41]].forEach(function (last) {
    fresh(function () {
        IO[29].types = mkList([["Aviate", 19], ["Ext. In", 1], last]);
        IO[29].type = { display_name: last[0], identifier: last[1] };
    });
    check(scOn() === "scOn 1", last[0] + " last: scOn 1, got " + scOn());
    check(from() === "Aviate|" + last[0], last[0] + " last: hardware before it stays hidden, got " + from());
});

// 26. without track names (failed scan) the position says nothing: unfiltered list, every entry a source
fresh(function () { german(); FAIL_NAMES = true; });
check(lastMenu(0).items.length === 9 && scOn() === "scOn 1", "failed scan, localized: unfiltered, scOn 1, got " + from() + " / " + scOn());
fresh(function () { FAIL_NAMES = true; });
check(lastMenu(0).items.length === 9 && scOn() === "scOn 0", "failed scan, English: No Input by name, got " + scOn());

// 27. no types list: nothing to take a position from
fresh(function () { german(); IO[29].types = null; });
check(from() === "-|-" && scOn() === "scOn 1", "null list: placeholders, routing counts as a source, got " + from() + " / " + scOn());
fresh(function () { german(); IO[29].types = []; });
check(from() === "-|-" && scOn() === "scOn 1", "empty list, got " + from() + " / " + scOn());

print("SC ROUTING TEST OK");
