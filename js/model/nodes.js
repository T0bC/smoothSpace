/*
 nodes.js  --  EQ-node weight curve (mirror of the gen~ node formula)

 WHAT   shape(type, f, freq, width) = 0..1 of one node at f Hz: type 0 low shelf, 1 bell (Gaussian in octaves,
        sigma = width / 2), 2 high shelf (both shelves: smoothstep across width, centred on freq).
        weight(nodes, f) = clamp(1 + sum over On nodes of amt * shape, 0, 2). nodesFrom(params) turns the
        n<k>On / Type / Freq / Amt / Width parameter values into six node records {on, type, freq, amt, width}.
 WHY    The view draws the curve continuously while the engine computes it at the 60 band centres; the formula is
        the same one as in gen/lib/nodes.genexpr and is pinned against it by test/nodes_test.js.
*/

"use strict";

// shape(type, f, freq, width): contribution shape of one node at frequency f
function shape(type, f, freq, width) {
    var d = Math.log(f / freq) / Math.LN2;
    if (type >= 0.5 && type < 1.5) { var z = d / (width * 0.5); return Math.exp(-0.5 * z * z); }
    var t = Math.max(0, Math.min(1, d / width + 0.5));
    var s = t * t * (3 - 2 * t);
    return type < 0.5 ? 1 - s : s;
}

// weight(nodes, f): band weight 0..2 at frequency f
function weight(nodes, f) {
    var acc = 1;
    for (var i = 0; i < nodes.length; i++) {
        var n = nodes[i];
        if (n.on > 0.5) acc += n.amt * shape(n.type, f, n.freq, n.width);
    }
    return Math.max(0, Math.min(2, acc));
}

// nodesFrom(p): the six node records from the parameter values
function nodesFrom(p) {
    var out = [];
    for (var k = 1; k <= 6; k++) {
        out.push({ on: p["n" + k + "On"], type: p["n" + k + "Type"], freq: p["n" + k + "Freq"], amt: p["n" + k + "Amt"], width: p["n" + k + "Width"] });
    }
    return out;
}

if (typeof module !== "undefined") {
    module.exports = { shape: shape, weight: weight, nodesFrom: nodesFrom };
}
