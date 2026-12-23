// about_link_test.js - jsc test for about_link.js
// What: a click opens the project page, or the releases page while a newer release exists; the release state is passed
//       on to the display. The expected URLs come from project.json.
// Run:  jsc test/about_link_test.js -- <project root>   (tools/run_tests.py does this). Prints "ABOUT LINK TEST OK".

var ROOT = String(arguments[0] || ".").replace(/\/?$/, "/");
var autowatch, inlets, outlets;
var outs = [], posts = [];
function outlet() { outs.push(Array.prototype.slice.call(arguments)); }
function post(s) { posts.push(String(s)); }
load(ROOT + "about_link.js");

var URLS = JSON.parse(read(ROOT + "project.json")).urls;
function eq(a, b, m) { if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error("FAIL: " + m + ": " + JSON.stringify(a) + " != " + JSON.stringify(b)); }

eq([inlets, outlets], [1, 2], "inlets / outlets");
bang(); eq(outs, [[0, URLS.page]], "click opens the project page");
outs = []; update(1); eq(outs, [[1, "updateDot", 1]], "newer release: dot on");
outs = []; bang(); eq(outs, [[0, URLS.releases]], "then the click opens the releases page");
outs = []; update(0); bang(); eq(outs, [[1, "updateDot", 0], [0, URLS.page]], "no newer release: dot off, project page");
eq(posts, [], "Console silent");
print("ABOUT LINK TEST OK");
