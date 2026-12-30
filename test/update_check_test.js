// update_check_test.js - jsc test for update_check.js
// What: several device instances of the file share one mocked `Global`. Checked: one plain GET per Max process, the
//       version compare (through check, reply, poll), silence on every failure, the poll qmetro and its time limit,
//       the retry of a request that never finished.
// Why:  the only file with network access and state shared between devices. No real request is ever sent: the
//       XMLHttpRequest here only records the call and lets the test answer it.
// Run:  jsc test/update_check_test.js -- <project root>   (tools/run_tests.py does this). Prints "UPDATE CHECK TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var autowatch, inlets, outlets;          // Max js globals the file assigns
var PROJECT = JSON.parse(read(ROOT + "project.json"));
var SRC = read(ROOT + "update_check.js");
var VERSION_LINE = /\bVERSION = "([^"]*)"/;
var VERSION = VERSION_LINE.exec(SRC)[1];
var checks = 0;

// Fails the run when the two values differ.
function eq(a, b, m) {
    checks++;
    if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error("FAIL: " + m + ": " + JSON.stringify(a) + " != " + JSON.stringify(b));
}

// One Max process: a shared Global store, a clock, a Console and the list of requests made. `offline` = "open" / "send"
// makes that call throw.
function world(offline) {
    var w = { store: {}, now: 1000000, posts: [], requests: [], offline: offline };
    // Same name = same object, for every instance of this process.
    w.Global = function (name) { return w.store[name] || (w.store[name] = {}); };
    // Records the calls; reply() lets the test move the request on.
    w.XHR = function () {
        var r = this;
        r.opened = []; r.headers = []; r.sent = []; r.readyState = 0; r.status = 0; r.responseText = "";
        r.open = function () { if (w.offline === "open") throw new Error("offline"); r.opened.push([].slice.call(arguments)); };
        r.setRequestHeader = function (k, v) { r.headers.push([k, v]); };
        r.send = function () { if (w.offline === "send") throw new Error("offline"); r.sent.push([].slice.call(arguments)); };
        r.reply = function (state, status, body) {
            r.readyState = state; r.status = status; r.responseText = body;
            r.onreadystatechange();
        };
        w.requests.push(r);
    };
    return w;
}

// Loads the file as one more device of process `w`, with its own function scope; `version` replaces the release number
// in the source, to compare two chosen releases.
function device(w, version) {
    var src = version === undefined ? SRC : SRC.replace(VERSION_LINE, 'VERSION = "' + version + '"');
    var d = { outs: [] };
    var make = new Function("Global", "XMLHttpRequest", "outlet", "post", "Date", src + "\nreturn { check: check, poll: poll };");
    var f = make(w.Global, w.XHR,
                 function () { d.outs.push([].slice.call(arguments)); },
                 function (s) { w.posts.push(String(s)); },
                 { now: function () { return w.now; } });
    d.check = f.check; d.poll = f.poll;
    // Returns the outlet messages since the last call.
    d.take = function () { return d.outs.splice(0); };
    return d;
}

// Outlet messages: qmetro on, and the answer of a finished check (qmetro off, then the mark).
var START = [[1, 1]];
function answer(mark) { return [[1, 0], [0, "update", mark]]; }

// check, reply with `body`, poll: the whole public path; expects the mark and a silent Console.
function path(body, mark, m, version, status) {
    var w = world(), d = device(w, version);
    d.check();
    eq(d.take(), START, m + ": qmetro started");
    w.requests[0].reply(4, status === undefined ? 200 : status, body);
    d.poll();
    eq(d.take(), answer(mark), m);
    eq(w.posts, [], m + ": Console silent");
}

// The response body of a release with tag `tag`.
function release(tag) { return JSON.stringify({ tag_name: tag }); }

// The release number matches the project.
eq(VERSION, PROJECT.version, "VERSION equals project.json version");

// Version compare against the release number in the file.
var p = VERSION.split(".").map(Number), Y = p[0], N = p[1], SAME = Y + "." + N;
[[(Y + 1) + ".0", 1, "newer year"],
 [Y + "." + (N + 1), 1, "newer number"],
 [SAME, 0, "equal"],
 [(Y - 1) + "." + (N + 99), 0, "older year, larger number"],
 ["v" + (Y + 1) + ".0", 1, "leading v, newer"],
 ["v" + SAME, 0, "leading v, equal"],
 [SAME + ".1", 1, "third part, newer"],
 [SAME + ".0", 0, "third part zero, equal"],
 ["latest", 0, "unparsable word"],
 ["release-" + (Y + 1) + ".1", 0, "unparsable prefix"],
 [String(Y + 1), 0, "unparsable, no number part"],
 ["", 0, "empty tag"]
].forEach(function (c) { path(release(c[0]), c[1], c[2] + " (" + c[0] + ")"); });

// Pairs that need another release number than the current one.
[["2026.9", "2026.10", 1], ["2026.10", "2026.9", 0], ["2026.2", "2026.1", 0], ["2026.5", "2027.1", 1],
 ["2026.1.2", "2026.1.10", 1], ["2026.1.10", "2026.1.2", 0]
].forEach(function (c) { path(release(c[1]), c[2], c[0] + " -> " + c[1], c[0]); });

// Unusable answers: no mark, nothing printed.
var BIG = (Y + 1) + ".1";
path('{"message":"Not Found"}', 0, "404 without tag_name", undefined, 404);
path("<html>rate limit", 0, "bad JSON");
path("", 0, "empty body");
path("null", 0, "JSON null");
path(JSON.stringify({ tag_name: [BIG] }), 0, "tag_name is a list");
path(JSON.stringify({ tag_name: Number(BIG) }), 0, "tag_name is a number");
path("", 0, "status 0", undefined, 0);

// Offline: open or send throws; no exception, the result is "unknown" for every device.
["open", "send"].forEach(function (where) {
    var w = world(where), a = device(w), b = device(w);
    a.check(); b.check();
    eq([a.take(), b.take()], [START, START], where + " throws: qmetros started");
    a.poll(); b.poll();
    eq([a.take(), b.take()], [answer(0), answer(0)], where + " throws: no mark");
    eq([w.requests.length, w.posts], [1, []], where + " throws: one attempt, Console silent");
});

// The request itself: one plain GET to the API URL, only the Accept header; partial states do not finish it.
var w = world(), a = device(w), b = device(w);
eq([inlets, outlets], [1, 2], "inlets / outlets");
eq(w.requests.length, 0, "loading sends nothing");
a.check();
var r = w.requests[0];
eq(r.opened, [["GET", PROJECT.urls.api]], "one GET to the API URL, asynchronous (no third argument)");
eq(r.headers, [["Accept", "application/vnd.github+json"]], "only the Accept header");
eq(r.sent, [[]], "sent once, without a body");

// Two devices: one request, the second gets the result by polling; a later one sends none.
b.check();
eq(w.requests.length, 1, "second device sends nothing");
eq([a.take(), b.take()], [START, START], "both qmetros started");
[1, 2, 3].forEach(function (state) {
    r.reply(state, 200, release(BIG));
    a.poll(); b.poll();
    eq([a.take(), b.take()], [[], []], "readyState " + state + " does not finish the check");
});
r.reply(4, 200, release(BIG));
a.poll(); b.poll();
eq([a.take(), b.take()], [answer(1), answer(1)], "both devices get the result");
w.now += 1000000;
var c = device(w);
c.check(); c.poll();
eq(c.take(), START.concat(answer(1)), "device loaded after the result");
eq(w.requests.length, 1, "one request in total");
eq(w.posts, [], "Console silent");

// Without an answer the qmetro stops after exactly 30 polls; a new check counts again.
w = world(); a = device(w);
["first check", "second check"].forEach(function (m) {
    a.check();
    eq(a.take(), START, m + ": qmetro started");
    for (var i = 0; i < 29; i++) a.poll();
    eq(a.take(), [], m + ": still polling after 29");
    a.poll();
    eq(a.take(), [[1, 0]], m + ": stops at poll 30, no mark message");
});
// A check in the middle of the count starts it again.
a.check();
for (var i = 0; i < 20; i++) a.poll();
a.check(); a.take();
for (i = 0; i < 29; i++) a.poll();
eq(a.take(), [], "count restarted by check");
eq(w.requests.length, 1, "pending request not repeated");

// A request that never finished is repeated only after more than 90000 ms.
w = world(); a = device(w); b = device(w);
a.check();
var t0 = w.now;
w.now = t0 + 89999; b.check();
eq(w.requests.length, 1, "pending for 89999 ms: not repeated");
w.now = t0 + 90000; b.check();
eq(w.requests.length, 1, "pending for 90000 ms: not repeated");
w.now = t0 + 90001; b.check();
eq(w.requests.length, 2, "older than 90000 ms: repeated");
w.now += 1; device(w).check();
eq(w.requests.length, 2, "the repeated request counts from its own start");
w.requests[1].reply(4, 200, release(BIG));
b.take(); b.poll();
eq(b.take(), answer(1), "answer of the repeated request");

print("UPDATE CHECK TEST OK (" + checks + " checks)");
