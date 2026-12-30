/*
 explain.js  --  the figures of "How it works"

 WHAT   Five small interactive SVG figures: the falling line of Space, the range lines, Space Width, Spread and Focus
        of Smooth, and a node. Levels and cuts come from DEMO_MODEL.analyse (the device's engine code); the node weight
        comes from the device's js/model/nodes.js.
 WHY    Each figure says one thing that the live display shows only in passing.
 USAGE  Load after demo.js; EXPLAIN.init() fills #fig-line, #fig-range, #fig-width, #fig-smooth and #fig-nodes when they
        scroll near. A figure's caption holds its main number in data-value.
        Sidechain "activity" (fig-line) is the rule of gen/lib/fft_bin.genexpr: smoothstep of the distance under the
        loudest level, none at spaceNoneAtDb, full at spaceFullAtDb, times a gate from -70 to -40 dB.
*/

"use strict";

(function (root) {
    var doc = root.document;
    var SR = 48000, BIN_HZ = SR / 2048, F0 = 40, F1 = 10000, THROTTLE_MS = 90;
    var signals = null;

    // make(): the figures' own loops of 1 s (whole cycles): soft noise, a bass note with a tick, one tone, a pad.
    function make() {
        if (signals) return signals;
        var seed = 7;
        var rnd = function () { seed = (seed * 16807) % 2147483647; return seed / 1073741823.5 - 1; };
        var noise = new Float32Array(SR), bass = new Float32Array(SR), tone = new Float32Array(SR), pad = new Float32Array(SR);
        var add = function (out, hz, amp) {
            var p = rnd() * Math.PI;
            for (var i = 0; i < SR; i++) out[i] += amp * Math.sin(2 * Math.PI * hz * i / SR + p);
        };
        var i, h;
        for (i = 0; i < SR; i++) noise[i] = 0.2 * rnd();
        for (h = 1; h <= 20; h++) add(bass, 98 * h, 0.4 / Math.pow(h, 1.5));
        add(bass, 3000, 0.4 * Math.pow(10, -25 / 20));
        add(tone, 1000, 0.3);
        [220, 277, 330].forEach(function (f) { for (var k = 1; k <= 12; k++) add(pad, f * k, 0.07 / k); });
        add(pad, 1500, 0.09);
        add(pad, 3700, 0.05);
        for (i = 0; i < SR; i++) pad[i] += 0.004 * rnd();
        signals = { noise: noise, bass: bass, tone: tone, pad: pad };
        return signals;
    }

    // analyse(main, sc, params): the engine's levels and cuts for a steady signal.
    function analyse(main, sc, params) {
        analyse.model = analyse.model || root.DEMO_MODEL.create();
        return analyse.model.analyse({ main: main, sc: sc, time: 0.5, warm: 0.12, params: params || {} });
    }

    // toParams(list): engine parameters of [[controlId, shownValue], ...].
    function toParams(list) {
        var out = {};
        list.forEach(function (c) { root.DEMO_MODEL.toEngine(c[0], c[1]).forEach(function (p) { out[p[0]] = p[1]; }); });
        return out;
    }

    // smooth01(t): smoothstep of t limited to 0..1.
    function smooth01(t) { var c = Math.max(0, Math.min(1, t)); return c * c * (3 - 2 * c); }

    // hzText(f): "98 Hz", "1.2 kHz".
    function hzText(f) { return f < 1000 ? Math.round(f) + " Hz" : (f / 1000).toFixed(1) + " kHz"; }

    // xOf(f, W) / hzOf(x, W): log frequency axis with room for the labels on the left.
    function xOf(f, W) { return 30 + Math.log(f / F0) / Math.log(F1 / F0) * (W - 36); }
    function hzOf(x, W) { return F0 * Math.pow(F1 / F0, (x - 30) / (W - 36)); }

    // columns(values, W): the largest value per 2 px column; values(bin) is read for the bins of the column.
    function columns(value, W) {
        var out = [];
        for (var x = 30; x <= W - 6; x += 2) {
            var a = hzOf(x - 1, W) / BIN_HZ, b = hzOf(x + 1, W) / BIN_HZ, v;
            if (b - a < 1) {                   // narrower than a bin: interpolate
                var u = hzOf(x, W) / BIN_HZ, i = Math.floor(u);
                v = value(i) * (1 - u + i) + value(i + 1) * (u - i);
            } else {
                v = -Infinity;
                for (var k = Math.ceil(a); k <= b; k++) v = Math.max(v, value(k));
            }
            out.push([x, v]);
        }
        return out;
    }

    // Panel(y, h, lo, hi): a plot band of the SVG with its value range.
    function panel(y, h, lo, hi) {
        return { y: y, h: h, at: function (v) { return y + h - (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo) * h; }, lo: lo, hi: hi };
    }

    // path(points, p): line through [x, value] points of panel p.
    function path(points, p) {
        return points.map(function (q, i) { return (i ? "L" : "M") + q[0].toFixed(1) + " " + p.at(q[1]).toFixed(1); }).join("");
    }

    // line(points, p, cls) / area(points, p, cls): one mark.
    function line(points, p, cls) { return "<path class=\"" + cls + "\" d=\"" + path(points, p) + "\"/>"; }
    function area(points, p, cls) {
        var base = p.at(p.lo).toFixed(1);
        return "<path class=\"" + cls + "\" d=\"" + path(points, p) + "L" + points[points.length - 1][0] + " " + base +
            "L" + points[0][0] + " " + base + "Z\"/>";
    }

    // text(x, y, str, anchor): a label.
    function text(x, y, str, anchor) {
        return "<text x=\"" + x + "\" y=\"" + y + "\"" + (anchor ? " text-anchor=\"" + anchor + "\"" : "") + ">" + str + "</text>";
    }

    // grid(p, W, unit): three horizontal grid lines with their values.
    function grid(p, W, unit) {
        return [p.lo, (p.lo + p.hi) / 2, p.hi].map(function (v) {
            return "<path class=\"grid\" d=\"M30 " + p.at(v) + "H" + (W - 6) + "\"/>" + text(26, p.at(v) + 4, Math.round(v) + (v === p.hi ? unit : ""), "end");
        }).join("");
    }

    // axis(W, y): frequency labels.
    function axis(W, y) {
        return [[100, "100 Hz"], [1000, "1 kHz"], [10000, "10 kHz"]].map(function (t) {
            return text(xOf(t[0], W), y, t[1], t[0] === 10000 ? "end" : "middle");
        }).join("");
    }

    // shell(fig, title, sentence, sliders): heading, text, sliders, drawing and caption of a figure.
    function shell(fig, title, sentence, sliders) {
        fig.innerHTML = "<h3>" + title + "</h3><p>" + sentence + "</p>" + sliders.map(function (s) {
            return "<label>" + s.label + " <input type=\"range\" min=\"" + s.min + "\" max=\"" + s.max + "\" step=\"" + s.step +
                "\" value=\"" + s.value + "\" data-unit=\"" + s.unit + "\"><output></output></label>";
        }).join("") + "<svg role=\"img\" aria-label=\"" + title + "\"></svg><p class=\"caption\" aria-live=\"polite\"></p>";
        return { fig: fig, svg: fig.querySelector("svg"), inputs: fig.querySelectorAll("input"), caption: fig.querySelector(".caption") };
    }

    // show(f, W, H, markup, caption, value): put a drawing and its caption into the figure.
    function show(f, W, H, markup, caption, value) {
        f.svg.setAttribute("viewBox", "0 0 " + W + " " + H);
        f.svg.innerHTML = markup;
        f.caption.textContent = caption;
        f.caption.setAttribute("data-value", value);
    }

    // run(f, draw): redraw on slider input and on a width change, at most every THROTTLE_MS.
    function run(f, draw) {
        var timer = null, width = 0;
        var redraw = function () {
            timer = null;
            width = Math.max(280, Math.round(f.svg.getBoundingClientRect().width));
            var values = Array.prototype.map.call(f.inputs, function (i) {
                i.nextElementSibling.textContent = i.value + i.getAttribute("data-unit");
                return Number(i.value);
            });
            draw(width, values);
        };
        var later = function () { if (!timer) timer = root.setTimeout(redraw, THROTTLE_MS); };
        Array.prototype.forEach.call(f.inputs, function (i) { i.addEventListener("input", later); });
        root.addEventListener("resize", function () { if (Math.round(f.svg.getBoundingClientRect().width) !== width) later(); });
        redraw();
        return later;
    }

    var FOCUS = { label: "Space Focus", min: 0, max: 100, step: 1, value: 66, unit: " %" };

    // figLine(fig): a flat line against the line that falls 3 dB per octave.
    function figLine(fig) {
        var s = make();
        var f = shell(fig, "Space compares with a falling line",
            "Lows are usually much louder than highs. Against a flat line, mostly the bass would count. " +
            "So the line falls 3 dB per octave. On the sidechain here: a bass note and a quiet high tone at 3 kHz. " +
            "Drag Space Focus up and only the strongest frequencies count.", [FOCUS]);
        var res = analyse(s.noise, s.bass);
        run(f, function (W, v) {
            var p = toParams([["spaceFocusAmt", v[0]]]), top = res.scRawMax + 8, H = 336, out = "", reach = [];
            var gate = smooth01((res.scRawMax + 70) / 30);
            var full = Math.min(p.spaceFullAtDb, p.spaceNoneAtDb - 0.1);
            [["if the line were flat", res.scDb, res.scRawMax, 0], ["the device: 3 dB per octave down", res.scWeightedDb, res.scMax, 3]]
                .forEach(function (kind, n) {
                    var spec = panel(18 + n * 164, 88, top - 60, top), duck = panel(116 + n * 164, 34, 0, 1);
                    var level = columns(function (k) { return res.scDb[k]; }, W);
                    var ref = level.map(function (q) { return [q[0], kind[2] - kind[3] * Math.log(Math.max(40, hzOf(q[0], W)) / 1000) / Math.LN2]; });
                    var act = columns(function (k) { return gate * smooth01((p.spaceNoneAtDb - (kind[2] - kind[1][k])) / (p.spaceNoneAtDb - full)); }, W);
                    var zone = ref.map(function (q) { return [q[0], Math.max(spec.lo, q[1] - p.spaceNoneAtDb)]; });
                    out += grid(spec, W, " dB") + "<path class=\"zone\" d=\"" + path(ref, spec) + path(zone.slice().reverse(), spec).replace("M", "L") + "Z\"/>" +
                        line(level, spec, "spec") + line(ref, spec, "space") + area(act, duck, "space-fill") +
                        text(30, spec.y - 6, kind[0]) + text(26, duck.y + 12, "duck", "end") + "<path class=\"grid\" d=\"M30 " + duck.at(0) + "H" + (W - 6) + "\"/>";
                    var last = 0;
                    act.forEach(function (q) { if (q[1] >= 0.5) last = hzOf(q[0], W); });
                    reach.push(last);
                });
            show(f, W, H, out + axis(W, H - 4), "With the falling line, Space ducks by half or more up to " + hzText(reach[1]) +
                ". With a flat line it would stop at " + hzText(reach[0]) + ". Only what reaches into the shaded band ducks anything.", Math.round(reach[1]));
        });
    }

    // figRange(fig): the two range lines; the loudest peak between them sets the height of the falling line.
    function figRange(fig) {
        var s = make(), lo = 40, hi = F1;
        var f = shell(fig, "The range lines choose what counts",
            "The loudest sidechain peak between the two lines sets the height of the falling line. " +
            "Drag the left line past the bass and watch it drop. Or Tab to a line and use the arrow keys.", []);
        var later;
        var move = function (which, hz) {
            if (which === "lo") lo = Math.max(F0, Math.min(hz, hi / Math.pow(2, 1 / 6)));
            else hi = Math.min(F1, Math.max(hz, lo * Math.pow(2, 1 / 6)));
            later();
        };
        var held = null;
        // the drawing is replaced on every change, so the pointer is followed on the svg itself
        f.svg.addEventListener("pointerdown", function (e) {
            var h = e.target.closest("[data-line]");
            if (!h) return;
            held = h.getAttribute("data-line");
            f.svg.setPointerCapture(e.pointerId);
            e.preventDefault();
        });
        f.svg.addEventListener("pointermove", function (e) {
            if (!held) return;
            var r = f.svg.getBoundingClientRect(), W = f.svg.viewBox.baseVal.width;
            move(held, hzOf((e.clientX - r.left) * W / r.width, W));
        });
        f.svg.addEventListener("pointerup", function () { held = null; });
        f.svg.addEventListener("pointercancel", function () { held = null; });
        f.svg.addEventListener("keydown", function (e) {
            var h = e.target.closest("[data-line]"), dir = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
            if (!h || !dir) return;
            e.preventDefault();
            var which = h.getAttribute("data-line");
            move(which, (which === "lo" ? lo : hi) * Math.pow(2, dir / 6));
        });
        later = run(f, function (W) {
            // a handle at the end of the plot means the end of the device's range
            var loHz = lo <= F0 ? 20 : lo, hiHz = hi >= F1 ? 20000 : hi;
            var res = analyse(s.noise, s.bass, { rangeLoHz: loHz, rangeHiHz: hiHz });
            var spec = panel(20, 120, -66, 0), duck = panel(164, 50, 0, 12), H = 236;
            var level = columns(function (k) { return res.scDb[k]; }, W);
            var ref = level.map(function (q) { return [q[0], res.scMax - 3 * Math.log(Math.max(40, hzOf(q[0], W)) / 1000) / Math.LN2]; });
            var out = grid(spec, W, " dB") + line(level, spec, "spec") + line(ref, spec, "space") +
                area(columns(function (k) { return res.disp[3][k]; }, W), duck, "space-fill") + grid(duck, W, " dB") +
                text(30, 12, "sidechain and falling line") + text(W - 18, duck.y - 4, "ducked", "end") + axis(W, H - 4);
            var focused = doc.activeElement && f.svg.contains(doc.activeElement) ? doc.activeElement.getAttribute("data-line") : null;
            [["lo", lo, "Range Low", loHz], ["hi", hi, "Range High", hiHz]].forEach(function (r) {
                var x = xOf(r[1], W).toFixed(1);
                out += "<g class=\"handle\" data-line=\"" + r[0] + "\" tabindex=\"0\" role=\"slider\" aria-label=\"" + r[2] + "\" aria-valuemin=\"20" +
                    "\" aria-valuemax=\"20000\" aria-valuenow=\"" + Math.round(r[3]) + "\"><rect x=\"" + (x - 12) + "\" y=\"20\" width=\"24\" height=\"194\"/><line x1=\"" +
                    x + "\" x2=\"" + x + "\" y1=\"20\" y2=\"214\"/><circle cx=\"" + x + "\" cy=\"32\" r=\"6\"/></g>";
            });
            show(f, W, H, out, "Range " + hzText(loHz) + " to " + hzText(hiHz) + ". The line passes 1 kHz at " + res.scMax.toFixed(1) +
                " dB. The lower it sits, the more quiet harmonics get to duck.", res.scMax.toFixed(2));
            if (focused) f.svg.querySelector("[data-line=" + focused + "]").focus({ preventScroll: true });
        });
    }

    // figWidth(fig): one sidechain peak and the area Space ducks around it.
    function figWidth(fig) {
        var s = make();
        var f = shell(fig, "Space Width", "Here the sidechain is a single tone. Turn up Space Width and watch the duck spread, up to a quarter octave to each side.",
            [{ label: "Space Width", min: 0, max: 100, step: 1, value: 0, unit: " %" }]);
        run(f, function (W, v) {
            var res = analyse(s.noise, s.tone, toParams([["spaceWidthAmt", v[0]]]));
            var spec = panel(20, 90, -80, 0), duck = panel(122, 60, 0, 12), H = 204, max = 0, n = 0, a = 0, b = 0, k;
            for (k = 1; k < 1025; k++) max = Math.max(max, res.disp[3][k]);
            for (k = 1; k < 1025; k++) if (res.disp[3][k] > max / 2) { if (!a) a = k; b = k; n++; }
            var octaves = n ? Math.log((b + 0.5) / (a - 0.5)) / Math.LN2 : 0;
            show(f, W, H, grid(spec, W, " dB") + line(columns(function (i) { return res.scDb[i]; }, W), spec, "spec") + grid(duck, W, " dB") +
                area(columns(function (i) { return res.disp[3][i]; }, W), duck, "space-fill") + text(30, 12, "sidechain") +
                text(W - 6, duck.y + 10, "ducked", "end") + axis(W, H - 4),
                "The ducked area is " + octaves.toFixed(2) + " octaves wide.", octaves.toFixed(3));
        });
    }

    // smoothFigure(f, W, res, curve): spectrum with the comparison line above, the Smooth cut below.
    function smoothFigure(W, res, top) {
        var spec = panel(top, 100, -90, -10), cut = panel(top + 114, 56, 0, 12);
        return grid(spec, W, " dB") + line(columns(function (k) { return res.mainDb[k]; }, W), spec, "spec") +
            line(columns(function (k) { return res.disp[0][k]; }, W), spec, "smooth") + grid(cut, W, " dB") +
            area(columns(function (k) { return Math.max(0, res.disp[1][k]); }, W), cut, "smooth-fill") + text(W - 6, cut.y + 10, "cut", "end");
    }

    // peakCut(res): the largest Smooth cut in dB.
    function peakCut(res) {
        var m = 0;
        for (var k = 0; k < 1025; k++) m = Math.max(m, res.disp[1][k]);
        return m;
    }

    // figSmooth(fig): Spread and Focus move the comparison line.
    function figSmooth(fig) {
        var s = make();
        var f = shell(fig, "Smooth cuts what sticks out",
            "Smooth draws a smoothed line (teal) through your sound (grey). Whatever pokes out above it gets turned down.", [
                { label: "Spread", min: 0.25, max: 3, step: 0.05, value: 1, unit: " oct" },
                { label: "Focus", min: 0, max: 100, step: 1, value: 50, unit: " %" }]);
        run(f, function (W, v) {
            var res = analyse(s.pad, null, toParams([["spreadOct", v[0]], ["focusAmt", v[1]]]));
            var H = 212;
            show(f, W, H, smoothFigure(W, res, 20) + text(30, 12, "pad and smoothed line") + axis(W, H - 4),
                "Small Spread catches only narrow peaks, large Spread broader bumps too. Focus moves the line from the average towards the peak tops. Largest cut: " +
                peakCut(res).toFixed(1) + " dB.", peakCut(res).toFixed(2));
        });
    }

    // figNodes(fig): one bell node at 1.5 kHz makes Smooth act less or more around it.
    function figNodes(fig) {
        var s = make(), nodes = root.require("js/model/nodes.js");
        var f = shell(fig, "Nodes", "A node is like an EQ point for Smooth. Drag Node amount below zero to spare the area around 1.5 kHz, above zero to hit it harder.",
            [{ label: "Node amount", min: -100, max: 100, step: 1, value: 100, unit: " %" }]);
        run(f, function (W, v) {
            var params = toParams([["n2On", 1], ["n2Type", 1], ["n2Freq", 1500], ["n2Amt", v[0]]]);
            var res = analyse(s.pad, null, params);
            var weight = panel(20, 40, 0, 2), H = 260, x = xOf(1500, W);
            var node = [{ on: 1, type: 1, freq: 1500, amt: v[0] / 100, width: 1 }];
            var curve = columns(function () { return 0; }, W).map(function (q) { return [q[0], nodes.weight(node, hzOf(q[0], W))]; });
            var at = Math.round(1500 / BIN_HZ), cut = Math.max(res.disp[1][at - 1], res.disp[1][at], res.disp[1][at + 1]);
            show(f, W, H, "<path class=\"grid\" d=\"M30 " + weight.at(1) + "H" + (W - 6) + "\"/>" + text(26, weight.at(1) + 4, "1x", "end") +
                text(26, weight.at(2) + 4, "2x", "end") + text(26, weight.at(0) + 4, "0x", "end") + line(curve, weight, "smooth") +
                "<circle class=\"smooth-fill\" cx=\"" + x + "\" cy=\"" + weight.at(1 + v[0] / 100) + "\" r=\"5\"/>" +
                text(30, 12, "how hard Smooth works") + smoothFigure(W, res, 70) + axis(W, H - 4),
                "Cut at the node, 1.5 kHz: " + cut.toFixed(1) + " dB.", cut.toFixed(2));
        });
    }

    // init(): fill each figure when it comes near the screen.
    function init() {
        var figures = { "fig-line": figLine, "fig-range": figRange, "fig-width": figWidth, "fig-smooth": figSmooth, "fig-nodes": figNodes };
        Object.keys(figures).forEach(function (id) {
            var fig = doc.getElementById(id);
            if (!root.IntersectionObserver) { figures[id](fig); return; }
            var seen = new root.IntersectionObserver(function (es) {
                if (!es.some(function (e) { return e.isIntersecting; })) return;
                seen.disconnect();
                figures[id](fig);
            }, { rootMargin: "200px" });
            seen.observe(fig);
        });
    }

    root.EXPLAIN = { init: init };
}(typeof window !== "undefined" ? window : this));
