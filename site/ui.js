/*
 ui.js  --  replica of the device around the two real views, plus transport and Info box

 WHAT   Builds the controls of the device from window.DEVICE_PATCH (number boxes, node knobs, shape menus, toggles,
        sidechain chips, labels), the two canvases, the scene buttons, Play / Pause, Reset and the Info box.
 WHY    Shows what the device looks like and does in Live without Live.
 USAGE  Load after demo.js; DEMOUI.init() builds everything and starts the demo.
*/

"use strict";

(function (root) {
    var doc = root.document;
    var DRAG_PX = 200;                  // drag distance for the full range of a control
    var HEADS = { "obj-251": "smooth", "obj-258": "space", "obj-263": "output" };
    var SPACE_IDS = ["spaceAmt", "spaceWidthAmt", "spaceFocusAmt", "spaceAttackMs", "spaceReleaseMs"];
    var SHAPES = [
        "M1 7.65h4.3v-1.3H1zM14.7 7.65H19v-1.3h-4.3zM5.37 7.61l3.34-5-1.08-.72-3.34 5zM7.7 3.15h4.6v-1.3H7.7zM11.29 2.61l3.34 5 1.08-.72-3.34-5zM14.63 6.39l-3.34 5 1.08.72 3.34-5zM12.3 10.85H7.7v1.3h4.6zM8.71 11.39l-3.34-5-1.08.72 3.34 5z",
        "M1 3.15h6.3v-1.3H1zM6.34 2.78l5.45 4.9.87-.96-5.45-4.9zM1 12.15h6.3v-1.3H1zM7.21 12.18l5.45-4.9-.87-.96-5.45 4.9zM11.7 7.65H19v-1.3h-7.3z",
        "M19 1.85h-6.3v1.3H19zM12.79 1.82l-5.45 4.9.87.96 5.45-4.9zM19 10.85h-6.3v1.3H19zM13.66 11.22l-5.45-4.9-.87.96 5.45 4.9zM8.3 6.35H1v1.3h7.3z"
    ];
    // menu order Low Shelf, Bell, High Shelf -> index into SHAPES (bell, low shelf, high shelf)
    var SHAPE_OF_TYPE = [1, 0, 2];
    var SIDECHAIN = { pad_lead: "Lead", pad_bass: "Bass" };     // track names shown in the SC From chip
    var patch = {}, boxes = {}, knobs = {}, menus = [], extra = {};

    // el(tag, cls, parent): create an element and append it.
    function el(tag, cls, parent) {
        var e = doc.createElement(tag);
        if (cls) e.className = cls;
        if (parent) parent.appendChild(e);
        return e;
    }

    // place(e, rect): put an element at a presentation rect of the device.
    function place(e, rect) {
        e.style.left = rect[0] + "px";
        e.style.top = rect[1] + "px";
        e.style.width = rect[2] + "px";
        e.style.height = rect[3] + "px";
        return e;
    }

    // showInfo(title, text): fill the Info box; no arguments = the idle hint.
    function showInfo(title, text) {
        var box = doc.getElementById("info");
        box.textContent = "";
        if (!title) {
            el("span", "hint", box).textContent = "Hover a control to read its Info text, like in Live's Info View.";
            return;
        }
        el("b", "", box).textContent = title;
        el("span", "", box).textContent = text;
    }

    // info(e, c): show the control's Info text while it is hovered or focused.
    function info(e, c) {
        var show = function () { showInfo(c.title, c.info); };
        e.addEventListener("pointerenter", show);
        e.addEventListener("focus", show);
    }

    // range(c): limits of a control as the patch has them.
    function range(c) { return { min: c.min, max: c.max, exp: c.exp || 1 }; }

    // toNorm(c, v) / fromNorm(c, t): value <-> knob travel 0..1, with the parameter's exponent.
    function toNorm(c, v) {
        var r = range(c);
        return Math.pow(Math.max(0, Math.min(1, (v - r.min) / (r.max - r.min))), 1 / r.exp);
    }
    function fromNorm(c, t) {
        var r = range(c), v = r.min + Math.pow(Math.max(0, Math.min(1, t)), r.exp) * (r.max - r.min);
        return c.unit === 5 ? Math.round(v) : Math.round(v * 100) / 100;
    }

    // format(c, v): the value as the box shows it.
    function format(c, v) {
        if (c.unit === 5) return Math.round(v) + " %";
        if (c.unit === 4) return v.toFixed(1) + " dB";
        if (c.unit === 3) return v < 1000 ? Math.round(v) + " Hz" : (v / 1000).toFixed(v < 10000 ? 2 : 1) + " kHz";
        if (c.unit === 2) return v < 100 ? v.toFixed(1) + " ms" : v < 1000 ? Math.round(v) + " ms" : (v / 1000).toFixed(2) + " s";
        return v.toFixed(2) + (c.unit === 9 ? " oct" : "");
    }

    // slider(e, c, id): make e a draggable, keyboard operable control; id() names the parameter it changes now.
    function slider(e, c, id) {
        var from = null, t = 0;
        e.tabIndex = 0;
        e.setAttribute("role", "slider");
        e.setAttribute("aria-valuemin", c.min);
        e.setAttribute("aria-valuemax", c.max);
        var set = function (v) { root.DEMO.setControl(id(), v); };
        var value = function () { return root.DEMO.state.values[id()]; };
        e.addEventListener("pointerdown", function (ev) {
            from = ev.clientY;
            t = toNorm(c, value());
            try { e.setPointerCapture(ev.pointerId); } catch (x) { /* a synthetic pointer */ }
            e.focus({ preventScroll: true });
            ev.preventDefault();
        });
        e.addEventListener("pointermove", function (ev) {
            if (from === null || ev.clientY === from) return;
            t = Math.max(0, Math.min(1, t + (from - ev.clientY) / DRAG_PX * (ev.shiftKey ? 0.1 : 1)));
            from = ev.clientY;
            set(fromNorm(c, t));
        });
        var up = function () { from = null; };
        e.addEventListener("pointerup", up);
        e.addEventListener("pointercancel", up);
        e.addEventListener("dblclick", function () { set(c.init); });
        e.addEventListener("keydown", function (ev) {
            var dir = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[ev.key];
            if (!dir) return;
            ev.preventDefault();
            var v = fromNorm(c, toNorm(c, value()) + dir * (ev.shiftKey ? 0.002 : 0.01));
            // a percent box counts whole percents: every key press moves at least one
            if (c.unit === 5 && v === value()) v = Math.max(c.min, Math.min(c.max, v + dir));
            set(v);
        });
        info(e, c);
    }

    // numbox(c, dev): a number box with a fill bar for percent values.
    function numbox(c, dev) {
        var e = place(el("div", "numbox", dev), c.rect), fill = c.unit === 5 ? el("i", "", e) : null, text = el("span", "", e);
        e.id = "c-" + c.id;
        e.setAttribute("aria-label", c.title || c.short);
        slider(e, c, function () { return c.id; });
        boxes[c.id] = { c: c, e: e, fill: fill, text: text };
    }

    // toggle(c, dev): Delta or Out.
    function toggle(c, dev) {
        var e = place(el("button", "toggle", dev), c.rect);
        e.type = "button";
        e.id = "c-" + c.id;
        e.textContent = c.text;
        e.addEventListener("click", function () { root.DEMO.setControl(c.id, root.DEMO.state.values[c.id] ? 0 : 1); });
        info(e, c);
        boxes[c.id] = { c: c, e: e };
    }

    // chip(c, dev): the sidechain menus, shown but fixed (the scene decides the sidechain).
    function chip(c, dev) {
        var e = place(el("div", "chip", dev), c.rect);
        e.id = "c-" + c.id;
        e.tabIndex = 0;
        info(e, c);
        extra[c.id] = e;
    }

    // arcPath(t0, t1): part of the 270 degree knob arc, t in 0..1 of the travel.
    function arcPath(t0, t1) {
        var a = function (t) { var d = (135 + 270 * t) * Math.PI / 180; return (25 + 10 * Math.cos(d)).toFixed(2) + " " + (12 + 10 * Math.sin(d)).toFixed(2); };
        return "M" + a(t0) + "A10 10 0 " + ((t1 - t0) * 270 > 180 ? 1 : 0) + " 1 " + a(t1);
    }

    // knob(c, suffix, dev): one of the three knobs; it shows the selected node.
    function knob(c, suffix, dev) {
        var e = place(el("div", "knob", dev), c.rect);
        e.innerHTML = "<svg viewBox=\"0 0 50 25\" aria-hidden=\"true\"><path class=\"track\" d=\"" + arcPath(0, 1) +
            "\"/><path class=\"val\"/></svg><span></span>";
        slider(e, c, function () { return "n" + root.DEMO.state.selected + suffix; });
        knobs[suffix] = { c: c, e: e };
    }

    // menu(c, k, dev): the filter shape menu of node k.
    function menu(c, k, dev) {
        var rect = [c.rect[0], c.rect[1], c.rect[2], 14];
        var e = place(el("div", "shape", dev), rect);
        e.innerHTML = "<svg viewBox=\"0 0 20 14\" aria-hidden=\"true\"><path/></svg><i></i>";
        var s = el("select", "", e);
        s.id = "c-" + c.id;
        s.setAttribute("aria-label", "Node " + k + " shape");
        c.enum.forEach(function (name, i) { el("option", "", s).textContent = name; s.options[i].value = i; });
        s.addEventListener("change", function () { root.DEMO.setControl(c.id, Number(s.value)); });
        info(e, c);
        info(s, c);
        menus[k] = { e: e, s: s };
    }

    // sync(): show the current values, selection and scene.
    function sync() {
        var st = root.DEMO.state, v = st.values, k = st.selected;
        var scene = root.DEMO_SIGNALS.filter(function (s) { return s.id === st.scene; })[0];
        Object.keys(boxes).forEach(function (id) {
            var b = boxes[id], c = b.c;
            if (c.cls === "live.text") { b.e.setAttribute("aria-pressed", v[id] ? "true" : "false"); return; }
            b.text.textContent = format(c, v[id]);
            b.e.setAttribute("aria-valuenow", v[id]);
            b.e.setAttribute("aria-valuetext", format(c, v[id]));
            if (b.fill) {
                var t = (v[id] - c.min) / (c.max - c.min), zero = c.min < 0 ? -c.min / (c.max - c.min) : 0;
                b.fill.style.left = Math.min(t, zero) * 100 + "%";
                b.fill.style.width = Math.abs(t - zero) * 100 + "%";
            }
        });
        SPACE_IDS.forEach(function (id) { boxes[id].e.classList.toggle("dim", !scene.sc); });
        Object.keys(knobs).forEach(function (suffix) {
            var n = knobs[suffix], id = "n" + k + suffix, t = toNorm(n.c, v[id]);
            n.e.id = "c-" + id;
            n.e.setAttribute("aria-label", "Node " + k + " " + { Freq: "frequency", Amt: "amount", Q: "Q" }[suffix]);
            n.e.setAttribute("aria-valuenow", v[id]);
            n.e.setAttribute("aria-valuetext", format(n.c, v[id]));
            n.e.querySelector("span").textContent = format(n.c, v[id]);
            var zero = suffix === "Amt" ? 0.5 : 0;
            n.e.querySelector(".val").setAttribute("d", Math.abs(t - zero) < 0.002 ? "" : arcPath(Math.min(t, zero), Math.max(t, zero)));
            n.e.classList.toggle("dim", !(st.params["n" + k + "On"] > 0.5));
        });
        for (var i = 1; i <= 6; i++) {
            var type = Math.round(st.params["n" + i + "Type"]), m = menus[i];
            m.s.value = type;
            m.e.querySelector("path").setAttribute("d", SHAPES[SHAPE_OF_TYPE[type]]);
            m.e.classList.toggle("sel", i === k);
            m.e.classList.toggle("off", !(st.params["n" + i + "On"] > 0.5));
        }
        extra.scType.textContent = "SC: " + (scene.sc ? SIDECHAIN[scene.id] || "Sidechain" : "No Input") + " \u25be";
        extra.scChannel.textContent = "Post FX \u25be";
        extra.scChannel.classList.toggle("dim", !scene.sc);
        Object.keys(extra.scenes).forEach(function (id) { extra.scenes[id].setAttribute("aria-pressed", id === st.scene ? "true" : "false"); });
        extra.play.textContent = st.playing ? "Pause" : "Play";
        doc.getElementById("status").textContent = scene.text;
    }

    // buildDevice(): every box of the patch at its presentation rect, plus the two canvases.
    function buildDevice() {
        var dev = doc.getElementById("dev");
        root.DEVICE_PATCH.forEach(function (c) {
            patch[c.id] = c;
            if (c.cls === "comment") {
                var lab = place(el("div", "label " + (HEADS[c.id] || (c.rect[0] < 58 ? "klabel" : "")), dev), c.rect);
                lab.textContent = c.text;
            } else if (c.cls === "live.numbox") numbox(c, dev);
            else if (c.cls === "live.text") toggle(c, dev);
            else if (/^sc/.test(c.id)) chip(c, dev);
        });
        ["Freq", "Amt", "Q"].forEach(function (s) { knob(patch["n1" + s], s, dev); });
        for (var k = 1; k <= 6; k++) menu(patch["n" + k + "Type"], k, dev);
        var display = place(el("canvas", "", dev), [58, 4, 360, 133]);
        display.id = "display";
        display.tabIndex = 0;
        display.setAttribute("aria-label", "Spectrum display with node handles and range lines");
        var strip = place(el("canvas", "", dev), [58, 153, 360, 12]);
        strip.id = "strip";
        var view = root.DEVICE_VIEW || { title: "View", info: "" };
        display.addEventListener("pointerenter", function () { showInfo(view.title, view.info); });
        display.addEventListener("focus", function () { showInfo(view.title, view.info); });
        root.DEMO.onInfo = function (text) { showInfo(view.title, text); };
        return [display, strip];
    }

    // button(parent, text, action): a transport button.
    function button(parent, text, action) {
        var b = el("button", "", parent);
        b.type = "button";
        b.textContent = text;
        b.addEventListener("click", action);
        return b;
    }

    // buildTransport(): Play / Pause, one button per scene and Reset.
    function buildTransport() {
        var t = doc.getElementById("transport");
        extra.play = button(t, "Pause", function () { root.DEMO.play(!root.DEMO.state.playing); });
        extra.play.className = "tp";
        var seg = el("div", "seg", t);
        extra.scenes = {};
        root.DEMO_SIGNALS.forEach(function (s) {
            extra.scenes[s.id] = button(seg, s.label, function () { root.DEMO.setScene(s.id); });
            extra.scenes[s.id].id = "scene-" + s.id;
        });
        button(t, "Reset", function () { root.location.reload(); }).className = "tp reset";
    }

    // init(): build the page and start the demo.
    function init() {
        buildTransport();
        var canvases = buildDevice();
        showInfo();
        root.DEMO.onChange = sync;
        root.DEMO.init(canvases[0], canvases[1]);
    }

    root.DEMOUI = { init: init };
}(typeof window !== "undefined" ? window : this));
