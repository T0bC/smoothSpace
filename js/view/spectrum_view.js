/*
 spectrum_view.js  --  spectrum and cut layers of the display

 WHAT   create(layout, paths) -> { draw(g, W, H, reader, delta) } with, bottom to top: dashed violet sidechain
        spectrum (routed only), grey output fill, Smooth cut hanging from the output line in the frequency hues,
        boost (same hue, lighter, towards the input), violet Space cut below both, dotted input outline, soft white
        smoothed line and the 10-stop hue output line. Delta shows only the cut colours and the output line.
        Cut depth uses the px-per-dB of the levels, independent of the display offset.
 WHY    Colour appears only where the device works; each cut is one smooth path with a horizontal gradient that
        carries one colour / alpha stop per band. These colours are data colours, not theme colours.
*/

"use strict";

// frequency hues, 10 stops evenly spaced on the log axis 20 Hz .. 20 kHz
var HUES = ["#ff4d5e", "#ff8a3d", "#ffc23d", "#b6f04a", "#3ee08f", "#2fd4c8", "#3cb8ff", "#5b7cff", "#9b6bff", "#d36bff"];
var VIOLET = [200 / 255, 168 / 255, 1];
var GREY = 154 / 255;

// hex(h): "#rrggbb" -> [r, g, b] 0..1
function hex(h) {
    return [parseInt(h.substr(1, 2), 16) / 255, parseInt(h.substr(3, 2), 16) / 255, parseInt(h.substr(5, 2), 16) / 255];
}
var HUE_RGB = HUES.map(hex);

// hueAt(t): interpolated hue at position t 0..1
function hueAt(t) {
    var u = Math.max(0, Math.min(1, t)) * (HUE_RGB.length - 1);
    var i = Math.min(HUE_RGB.length - 2, Math.floor(u)), f = u - i, a = HUE_RGB[i], b = HUE_RGB[i + 1];
    return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

// cutAlpha(c): opacity of a cut of c dB
function cutAlpha(c) { return Math.min(1, c / 0.6) * Math.max(0.25, Math.min(0.85, c / 9)); }

// create(layout, paths): spectrum drawing with per-size caches
function create(layout, paths) {
    var B = layout.BANDS;
    var xs = new Float64Array(B), yL = new Float64Array(B), yS = new Float64Array(B), yO = new Float64Array(B);
    var yA = new Float64Array(B), yB = new Float64Array(B), al = new Float64Array(B);
    var bandHue = [], cacheW = -1, hueGrad = null;

    // prepare(g, W): band x positions, band hues and the output-line gradient for this width
    function prepare(g, W) {
        if (W === cacheW) return;
        cacheW = W;
        for (var i = 0; i < B; i++) {
            xs[i] = layout.xOfHz(layout.bandHz(i), W);
            bandHue[i] = hueAt(Math.log(layout.bandHz(i) / layout.F_MIN) / Math.log(layout.F_MAX / layout.F_MIN));
        }
        hueGrad = g.pattern_create_linear(layout.xOfHz(layout.F_MIN, W), 0, layout.xOfHz(layout.F_MAX, W), 0);
        for (i = 0; i < HUE_RGB.length; i++) {
            hueGrad.add_color_stop_rgba(i / (HUE_RGB.length - 1), HUE_RGB[i][0], HUE_RGB[i][1], HUE_RGB[i][2], 0.9);
        }
    }

    // lineFull(g, W, y): path through all bands, extended flat to both edges
    function lineFull(g, W, y) {
        g.move_to(0, y[0]);
        g.line_to(xs[0], y[0]);
        paths.along(g, xs, y, B);
        g.line_to(W, y[B - 1]);
    }

    // fillShape(g, W, top, bottom, rgb): area between two band curves, one gradient with alpha per band (al);
    // rgb = fixed colour, null = the band hue
    function fillShape(g, W, top, bottom, rgb) {
        var p = g.pattern_create_linear(0, 0, W, 0), c = rgb || bandHue[0], i;
        p.add_color_stop_rgba(0, c[0], c[1], c[2], al[0]);
        for (i = 0; i < B; i++) {
            c = rgb || bandHue[i];
            p.add_color_stop_rgba(xs[i] / W, c[0], c[1], c[2], al[i]);
        }
        p.add_color_stop_rgba(1, c[0], c[1], c[2], al[B - 1]);
        g.move_to(xs[0], top[0]);
        paths.along(g, xs, top, B);
        paths.back(g, xs, bottom, B);
        g.close_path();
        g.set_source(p);
        g.fill();
    }

    // sidechain(g, H, r): dashed violet line where the sidechain is above -78 dB
    function sidechain(g, H, r) {
        var on = false;
        g.save();
        g.set_source_rgba(VIOLET[0], VIOLET[1], VIOLET[2], 0.4);
        g.set_line_width(1);
        g.set_dash(2, 2);
        for (var i = 0; i < B; i++) {
            if (r.Lsc[i] > -78) {
                var y = layout.yOfDb(r.Lsc[i], H, r.off);
                if (on) g.line_to(xs[i], y); else g.move_to(xs[i], y);
                on = true;
            } else on = false;
        }
        g.stroke();
        g.restore();
    }

    // draw(g, W, H, reader, delta): all spectrum and cut layers
    function draw(g, W, H, r, delta) {
        var i, minY = H, pxdb = layout.pxPerDb(H);
        prepare(g, W);
        for (i = 0; i < B; i++) {
            yL[i] = layout.yOfDb(r.L[i], H, r.off);
            yS[i] = layout.yOfDb(r.S[i], H, r.off);
            yO[i] = layout.yOfDb(r.outDb[i], H, r.off);
            if (yO[i] < minY) minY = yO[i];
        }
        if (r.sidechain) sidechain(g, H, r);
        if (!delta) {
            var v = g.pattern_create_linear(0, minY, 0, H);
            v.add_color_stop_rgba(0, GREY, GREY, GREY, 0.14);
            v.add_color_stop_rgba(1, GREY, GREY, GREY, 0.03);
            g.move_to(0, H);
            g.line_to(0, yO[0]);
            g.line_to(xs[0], yO[0]);
            paths.along(g, xs, yO, B);
            g.line_to(W, yO[B - 1]);
            g.line_to(W, H);
            g.close_path();
            g.set_source(v);
            g.fill();
        }
        if (r.anyS) {
            for (i = 0; i < B; i++) { al[i] = cutAlpha(r.cs[i]); yB[i] = yO[i] + r.cs[i] * pxdb; }
            fillShape(g, W, yO, yB, null);
        }
        if (r.anyB) {
            for (i = 0; i < B; i++) { al[i] = 0.5 * cutAlpha(r.bs[i]); yB[i] = yO[i] + r.bs[i] * pxdb; }
            fillShape(g, W, yO, yB, null);
        }
        if (r.anyP) {
            for (i = 0; i < B; i++) {
                al[i] = cutAlpha(r.cp[i]);
                yA[i] = yO[i] + (r.cs[i] + r.bs[i]) * pxdb;
                yB[i] = yA[i] + r.cp[i] * pxdb;
            }
            fillShape(g, W, yA, yB, VIOLET);
        }
        if (!delta) {
            g.save();
            g.set_source_rgba(0.741, 0.741, 0.741, 0.35);                  // #bdbdbd
            g.set_line_width(1);
            g.set_dash(1, 2);
            lineFull(g, W, yL);
            g.stroke();
            g.restore();
            g.set_line_join("round");
            g.set_line_cap("round");
            g.move_to(xs[0], yS[0]);
            paths.along(g, xs, yS, B);
            g.set_source_rgba(1, 1, 1, 0.12);
            g.set_line_width(4);
            g.stroke();
            g.move_to(xs[0], yS[0]);
            paths.along(g, xs, yS, B);
            g.set_source_rgba(1, 1, 1, 0.45);
            g.set_line_width(2.2);
            g.stroke();
        }
        g.set_source(hueGrad);
        g.set_line_width(1.3);
        lineFull(g, W, yO);
        g.stroke();
        g.set_line_width(1);
    }

    return { draw: draw };
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
