/*
 demo.js  --  runs the device's two views in the browser on the engine model

 WHAT   Creates DEMO_MODEL, binds its arrays as the buffers ---meta / ---disp / ---view, runs main_view.js (page
        script) and node_strip.js (its own scope), and keeps parameters in step: a control change goes to the model
        and both views; a view's outlet message (drag, double-click, key, On square) goes to the model and the page.
 WHY    The device code runs unmodified; this file plays the role of the patch.
 USAGE  Load after shim.js, device/*.js, signals.js, model.js. window.DEMO: init(displayCanvas, stripCanvas),
        setScene(id), setControl(id, shownValue), select(node), play(on), seek(sec), recordStep(ms) (page opened with
        #record: the clock is virtual), state, recording. ui.js sets DEMO.onChange() and DEMO.onInfo(text).
*/

"use strict";

(function (root) {
    var FRAME_MS = 1000 / 30;           // the device polls with a 30 fps metro
    var RELEASES = "https://github.com/T0bC/smoothSpace/releases";
    var REC = /record/.test((root.location && root.location.hash) || "");
    var vnow = 1000, last = null, lastFrame = 0, visible = true, raf = false;
    var model = null, strip = null, stripSurface = null, down = null, ready = false;
    var D = {
        state: { params: {}, values: {}, selected: 1, scene: null, playing: true },
        recording: REC, onChange: null, onInfo: null
    };

    // changed(): tell the page that values, selection or scene changed.
    function changed() { if (D.onChange && ready) D.onChange(); }

    // echo(name, v): a parameter echo (engine units) to both views.
    function echo(name, v) {
        root.messagename = name;
        root.anything(v);
        strip.echo(name, v);
    }

    // setEngine(name, v): take one engine parameter into the page, the model and the views.
    function setEngine(name, v) {
        D.state.params[name] = v;
        model.setParam(name, v);
        echo(name, v);
        var shown = root.DEMO_MODEL.fromEngine(name, v);
        if (shown) D.state.values[shown[0]] = shown[1];
    }

    // setControl(id, v): a control of the device replica changed to the shown value v.
    function setControl(id, v) {
        D.state.values[id] = v;
        if (id === "viewOut") root.viewOut(v);
        else root.DEMO_MODEL.toEngine(id, v).forEach(function (p) {
            D.state.params[p[0]] = p[1];
            model.setParam(p[0], p[1]);
            echo(p[0], p[1]);
        });
        changed();
        refresh();
    }

    // select(k): choose the node the knobs and both views show.
    function select(k) {
        D.state.selected = k;
        root.selNode(k);
        strip.selNode(k);
        changed();
        refresh();
    }

    // fromView(a): an outlet message of a view: [outlet, name, value].
    function fromView(a) {
        if (a[0] === 2) { root.open(RELEASES, "_blank", "noopener"); return; }
        if (a[0] !== 1) return;              // outlet 0: theme tokens, outlet 3: mute of the display FFT
        if (a[1] === "selNode") { select(Number(a[2])); return; }
        setEngine(String(a[1]), Number(a[2]));
        changed();
        refresh();
    }

    // makeStrip(canvas): node_strip.js in its own scope, because its globals have the names of main_view.js.
    function makeStrip(canvas) {
        stripSurface = root.SHIM.surface(canvas, 360, 12);
        var src = root.SHIM.files["node_strip.js"] +
            "\nreturn { echo: function (n, v) { messagename = n; anything(v); }, selNode: selNode, paint: paint," +
            " onclick: onclick, onidle: onidle, onidleout: onidleout };\n//# sourceURL=smoothSpace/node_strip.js";
        var make = new Function("mgraphics", "outlet", "messagename", src);
        return make.call({ box: root.box }, stripSurface,
            function () { fromView(Array.prototype.slice.call(arguments)); }, "");
    }

    // paint(): repaint both views if one asked for it.
    function paint() {
        if (!root.SHIM.takeDirty()) return;
        root.SHIM.main.clear();
        root.paint();
        stripSurface.clear();
        strip.paint();
    }

    // refresh(): show a change at once, also while paused.
    function refresh() {
        if (!model) return;
        root.bang();
        paint();
    }

    // tick(sec): advance the model by sec, let the display poll and paint.
    function tick(sec) {
        if (D.state.playing && sec > 0) model.advance(sec);
        refresh();
    }

    // running(): the loop only works while the page is shown and the device is on screen.
    function running() { return !REC && visible && !root.document.hidden; }

    // frame(now): animation callback at 30 fps; stops while not running().
    function frame(now) {
        if (!running()) { raf = false; last = null; return; }
        root.requestAnimationFrame(frame);
        if (now - lastFrame < FRAME_MS - 4) return;
        lastFrame = now;
        var sec = last === null ? 0 : Math.min(0.25, (now - last) / 1000);
        last = now;
        tick(sec);
    }

    // wake(): start the loop if it may run and is not running.
    function wake() {
        if (raf || !running()) return;
        raf = true;
        root.requestAnimationFrame(frame);
    }

    // at(e, canvas): pointer position in view pixels.
    function at(e, canvas) {
        var r = canvas.getBoundingClientRect();
        return [e.clientX - r.left, e.clientY - r.top];
    }

    // bindDisplay(canvas): pointer and key events -> the display's Max handlers.
    function bindDisplay(canvas) {
        canvas.addEventListener("pointerdown", function (e) {
            var p = at(e, canvas);
            down = e.pointerId;
            try { canvas.setPointerCapture(e.pointerId); } catch (x) { /* a synthetic pointer */ }
            canvas.focus({ preventScroll: true });
            root.onclick(p[0], p[1], 1, e.metaKey || e.ctrlKey ? 1 : 0, e.shiftKey ? 1 : 0, 0, e.altKey ? 1 : 0);
            paint();
            e.preventDefault();
        });
        canvas.addEventListener("pointermove", function (e) {
            var p = at(e, canvas);
            if (down !== null) root.ondrag(p[0], p[1], 1); else root.onidle(p[0], p[1]);
            paint();
        });
        var up = function (e) {
            if (down === null) return;
            down = null;
            var p = at(e, canvas);
            root.ondrag(p[0], p[1], 0);
            paint();
        };
        canvas.addEventListener("pointerup", up);
        canvas.addEventListener("pointercancel", up);
        canvas.addEventListener("pointerleave", function () { if (down === null) { root.onidleout(); paint(); } });
        canvas.addEventListener("dblclick", function (e) {
            var p = at(e, canvas);
            root.ondblclick(p[0], p[1], 1, 0, e.shiftKey ? 1 : 0, 0, e.altKey ? 1 : 0);
            paint();
        });
        canvas.addEventListener("keydown", function (e) {
            var code = { ArrowLeft: 28, ArrowRight: 29, ArrowUp: 30, ArrowDown: 31, Delete: 127, Backspace: 8 }[e.key];
            if (!code || e.metaKey || e.ctrlKey) return;
            root.onkeydown(code, code, 1, 0, e.shiftKey ? 1 : 0);
            e.preventDefault();
            paint();
        });
    }

    // bindStrip(canvas): pointer events -> the node strip's handlers.
    function bindStrip(canvas) {
        canvas.addEventListener("pointerdown", function (e) { var p = at(e, canvas); strip.onclick(p[0], p[1], 1); paint(); e.preventDefault(); });
        canvas.addEventListener("pointermove", function (e) { var p = at(e, canvas); strip.onidle(p[0], p[1]); paint(); });
        canvas.addEventListener("pointerleave", function () { strip.onidleout(); paint(); });
    }

    // setScene(id): choose the signals; the parameters stay.
    function setScene(id) {
        D.state.scene = id;
        model.setScene(id);
        changed();
        refresh();
    }

    // defaults(): the initial value of every parameter: the patch's controls, then the view's own defaults.
    function defaults() {
        var viewDefaults = {};
        Object.keys(root.params).forEach(function (n) { viewDefaults[n] = root.params[n]; });
        Object.keys(viewDefaults).forEach(function (n) { setEngine(n, viewDefaults[n]); });
        root.DEVICE_PATCH.concat(root.DEVICE_HIDDEN || []).forEach(function (c) {
            if (c.init === null || c.init === undefined || /^n\d/.test(c.id)) return;
            setControl(c.id, c.init);
        });
    }

    // init(display, stripCanvas): bind the canvases and buffers, set the defaults, start the loop.
    function init(display, stripCanvas) {
        var SHIM = root.SHIM;
        if (REC) root.Date.now = function () { return vnow; };
        SHIM.attach(display, 360, 133);
        SHIM.guardHandlers();
        model = root.DEMO_MODEL.create();
        D.model = model;
        SHIM.onOutlet = fromView;
        SHIM.onBox = function (name, text) { if (name === "annotation" && D.onInfo) D.onInfo(text); };
        strip = makeStrip(stripCanvas);
        var first = root.DEMO_SIGNALS[0].id;
        model.setScene(first);
        D.state.scene = first;
        SHIM.store["---meta"] = { frames: model.meta.length, chans: 1, d: [model.meta] };
        SHIM.store["---disp"] = { frames: 1025, chans: 4, d: model.disp };
        SHIM.store["---view"] = { frames: 4096, chans: 2, d: model.view };
        root.buffers("---meta", "---disp", "---view");
        defaults();
        bindDisplay(display);
        bindStrip(stripCanvas);
        if (root.IntersectionObserver) {
            new root.IntersectionObserver(function (es) { visible = es[0].isIntersecting; wake(); }).observe(display);
        }
        root.document.addEventListener("visibilitychange", wake);
        model.advance(0.5);
        ready = true;
        changed();
        refresh();
        wake();
    }

    // seek(sec): jump to a time of the signal loop.
    function seek(sec) { model.seek(sec); last = null; refresh(); }

    // play(on): run or hold the signal.
    function play(on) { D.state.playing = !!on; last = null; changed(); }

    // recordStep(ms): recording mode: advance the virtual clock by ms and paint synchronously.
    function recordStep(ms) { vnow += ms; tick(ms / 1000); }

    D.init = init;
    D.setScene = setScene;
    D.setControl = setControl;
    D.select = select;
    D.play = play;
    D.seek = seek;
    D.recordStep = recordStep;
    root.DEMO = D;
}(typeof window !== "undefined" ? window : this));
