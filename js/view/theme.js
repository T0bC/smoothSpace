/*
 theme.js  --  the fixed canvas grey and the fallback theme colours of both views

 WHAT   CANVAS = grey level 0..1 of the display canvas (#1e1e1e). FALLBACK = {accent, fg, dim} as [r, g, b, a], used
        until the theme colours of live.colors arrive.
 WHY    The display and the node strip must agree on these values. The entry files load this module and hand the
        values to the view modules.
*/

"use strict";

var CANVAS = 0.118;
var FALLBACK = { accent: [1, 0.655, 0.2, 1], fg: [0.878, 0.878, 0.878, 1], dim: [0.541, 0.541, 0.541, 1] };

if (typeof module !== "undefined") {
    module.exports = { CANVAS: CANVAS, FALLBACK: FALLBACK };
}
