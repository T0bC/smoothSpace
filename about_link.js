// about_link.js - classic `js` object: the address behind the info icon of the display.
//
// What: a click on the icon (bang) gives the URL to open: the project page, or the releases page while a newer
//       release exists. The release state is passed on to the display, which draws the dot on the icon.
// Why:  the icon is drawn by the display v8ui; the URLs live in one small script.
// Inlet: bang = icon clicked, `update <0|1>` from update_check.js.
// Outlets: 0 -> URL for the `;max launchbrowser` message, 1 -> `updateDot <0|1>` for the display. Console: silent.

"use strict";
// Max js globals: plain assignment (a `var` here shadows the js object property, Max then ignores it)
autowatch = 0;
inlets = 1;
outlets = 2;

var PAGE_URL = "https://t0bc.github.io/smotheSpace/";
var RELEASES_URL = "https://github.com/T0bC/smotheSpace/releases";

var newer = 0;   // 1 while a newer release exists

// bang(): the icon was clicked.
function bang() { outlet(0, newer ? RELEASES_URL : PAGE_URL); }

// update(v): result of the release check.
function update(v) {
    newer = Number(v) ? 1 : 0;
    outlet(1, "updateDot", newer);
}
