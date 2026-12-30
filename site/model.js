/*
 model.js  --  window.DEMO_MODEL: the demo page's bridge between the signal loops, the engine and the device display

 WHAT   m = DEMO_MODEL.create() holds one engine (window.SMOOTH_ENGINE, device/engine.js) with the device's defaults
        (window.DEVICE_PATCH / DEVICE_HIDDEN, device/info.js) and plays the loops of window.DEMO_SIGNALS into it.
          m.setScene(id | { main, sc })   choose the loop and go to its start; m.scene
          m.setParam(name, value)         a gen~ Param of the engine, or "outGainDb" (stored only)
          m.seek(sec)                     go to a time; the state is rebuilt from a warm-up, so it repeats exactly
          m.advance(seconds)              process all 512-sample hops of that time (the loop wraps); m.time
          m.disp   4 Float64Array(1025)   the engine's dispBuf
          m.view   2 Float64Array(4096)   display FFT magnitudes (8192 points, Hann), main and sidechain
          m.meta   Float64Array(16)       0..3 held input peaks main L / R, sidechain L / R; 4 sample rate
        The arrays keep their identity. m.options.warm = warm-up in seconds (shorter = faster, less settled).
        m.analyse({ scene | main, sc, time, params, warm }) returns a static result from a fresh engine with the
        device defaults plus `params`: { disp, mainDb, scDb, scWeightedDb, scMax, scRawMax, gain }; the levels are
        those the cuts in disp were made from.
        DEMO_MODEL.toEngine(controlId, displayValue) -> [[param, value], ...] as the patch wires the controls
        ([] for view and routing controls); DEMO_MODEL.fromEngine(param, value) -> [controlId, displayValue] | null.
 WHY    The page shows the device's own display from the device's own engine code.
 USAGE  Load after device/info.js, device/engine.js and signals.js. L = R on both inputs.
*/
"use strict";

(function (root) {
    var SR = 48000, HOP = 512, N = 2048, BINS = 1025, VIEW_N = 8192;
    var MAX_STEP = 0.25;                              // longest time one advance() processes, seconds
    var PEAK_DECAY = Math.exp(-1 / (0.3 * SR));       // peak hold, as the device's outer gen~
    var tables = {};

    // fftTables(n): bit-reversed order, twiddles and periodic Hann window for size n
    function fftTables(n) {
        if (tables[n]) return tables[n];
        var t = { rev: new Int32Array(n), cos: new Float64Array(n / 2), sin: new Float64Array(n / 2),
                  win: new Float64Array(n), re: new Float64Array(n), im: new Float64Array(n) };
        for (var i = 0; i < n; i++) {
            var r = 0;
            for (var b = 1, m = i; b < n; b <<= 1, m >>= 1) r = (r << 1) | (m & 1);
            t.rev[i] = r;
            t.win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / n);
        }
        for (var k = 0; k < n / 2; k++) {
            t.cos[k] = Math.cos(2 * Math.PI * k / n);
            t.sin[k] = -Math.sin(2 * Math.PI * k / n);
        }
        tables[n] = t;
        return t;
    }

    // fft(t): in-place radix-2 FFT of t.re / t.im, which hold the input in bit-reversed order
    function fft(t) {
        var re = t.re, im = t.im, n = re.length;
        for (var size = 2; size <= n; size <<= 1) {
            var half = size >> 1, step = n / size;
            for (var k = 0; k < half; k++) {
                var wr = t.cos[k * step], wi = t.sin[k * step];
                for (var a = k; a < n; a += size) {
                    var b = a + half;
                    var xr = re[b] * wr - im[b] * wi, xi = re[b] * wi + im[b] * wr;
                    re[b] = re[a] - xr;
                    im[b] = im[a] - xi;
                    re[a] += xr;
                    im[a] += xi;
                }
            }
        }
    }

    // load(t, main, sc, end): windowed frame ending before sample `end` of the loops, main as real, sc as imaginary part
    function load(t, main, sc, end) {
        var n = t.re.length, len = main.length;
        var at = ((end - n) % len + len) % len;
        for (var i = 0; i < n; i++) {
            var k = t.rev[i];
            t.re[k] = main[at] * t.win[i];
            t.im[k] = sc ? sc[at] * t.win[i] : 0;
            if (++at === len) at = 0;
        }
    }

    // Player(): one engine with its buffers and frame inputs
    function Player() {
        var i;
        this.engine = root.SMOOTH_ENGINE.create();
        this.disp = [new Float64Array(BINS), new Float64Array(BINS), new Float64Array(BINS), new Float64Array(BINS)];
        this.meta = new Float64Array(16);
        this.meta[4] = SR;
        this.engine.setBuffer("metaBuf", [this.meta]);
        this.engine.setBuffer("dispBuf", this.disp);
        var f = [];
        for (i = 0; i < 4; i++) f.push(new Float64Array(N));
        var index = new Float64Array(N);
        for (i = 0; i < N; i++) index[i] = i;
        // left = right on both inputs
        this.spec = f;
        this.inputs = [f[0], f[1], f[0], f[1], f[2], f[3], f[2], f[3], index];
        this.params = {};
        var list = (root.DEVICE_PATCH || []).concat(root.DEVICE_HIDDEN || []);
        for (i = 0; i < list.length; i++) {
            if (list[i].init === null) continue;
            var sent = toEngine(list[i].id, list[i].init);
            for (var j = 0; j < sent.length; j++) this.set(sent[j][0], sent[j][1]);
        }
    }

    // set(name, v): keep the value and pass it on (the output gain has no place in this engine)
    Player.prototype.set = function (name, v) {
        if (name !== "outGainDb") this.engine.setParam(name, v);
        this.params[name] = v;
    };

    // reset(): fresh engine state with the current parameters
    Player.prototype.reset = function () {
        var i;
        this.engine.reset();
        for (var name in this.params) this.set(name, this.params[name]);
        for (i = 0; i < 4; i++) {
            this.disp[i].fill(0);
            this.meta[i] = 0;
        }
    };

    // hop(main, sc, end): the frame ending at sample `end`, and the peaks of its 512 new samples
    Player.prototype.hop = function (main, sc, end) {
        var t = fftTables(N), re = t.re, im = t.im;
        var mRe = this.spec[0], mIm = this.spec[1], sRe = this.spec[2], sIm = this.spec[3];
        load(t, main, sc, end);
        fft(t);
        // two real signals out of one complex transform
        for (var k = 0; k < N; k++) {
            var j = (N - k) & (N - 1);
            mRe[k] = 0.5 * (re[k] + re[j]);
            mIm[k] = 0.5 * (im[k] - im[j]);
            sRe[k] = 0.5 * (im[k] + im[j]);
            sIm[k] = 0.5 * (re[j] - re[k]);
        }
        this.engine.run(this.inputs, N);
        var len = main.length, at = ((end - HOP) % len + len) % len;
        var pm = this.meta[0], ps = this.meta[2];
        for (var i = 0; i < HOP; i++) {
            pm = Math.max(Math.abs(main[at]), pm * PEAK_DECAY);
            ps = Math.max(sc ? Math.abs(sc[at]) : 0, ps * PEAK_DECAY);
            if (++at === len) at = 0;
        }
        this.meta[0] = this.meta[1] = pm;
        this.meta[2] = this.meta[3] = ps;
    };

    // signals(source): { main, sc } of a scene id or a custom object
    function signals(source) {
        var s = typeof source === "string" ? root.DEMO_SIGNALS.get(source) : source;
        if (!s || !s.main) throw new Error("unknown scene " + source);
        return { main: s.main, sc: s.sc || null };
    }

    // Model(): the player, its position in the loop and the display spectra
    function Model() {
        this.player = new Player();
        this.disp = this.player.disp;
        this.meta = this.player.meta;
        this.view = [new Float64Array(VIEW_N / 2), new Float64Array(VIEW_N / 2)];
        this.options = { warm: 0.6 };
        this.scene = null;
        this.time = 0;
        this.pos = 0;          // end of the last processed frame, in samples of the loop
        this.rest = 0;         // time passed since then, in samples
        this.source = null;
    }

    // setScene(source): choose the loop and go to its start
    Model.prototype.setScene = function (source) {
        this.source = signals(source);
        this.scene = typeof source === "string" ? source : null;
        this.seek(0);
    };

    // setParam(name, v): a gen~ Param or outGainDb
    Model.prototype.setParam = function (name, v) {
        this.player.set(name, v);
    };

    // wrap(samples): position inside the loop
    Model.prototype.wrap = function (samples) {
        var len = this.source.main.length;
        return (samples % len + len) % len;
    };

    // run(hops): process the hops that follow the present position
    Model.prototype.run = function (hops) {
        for (var i = 0; i < hops; i++) {
            this.pos = this.wrap(this.pos + HOP);
            this.player.hop(this.source.main, this.source.sc, this.pos);
        }
    };

    // spectrum(): display magnitudes of the 8192 samples before the present position
    Model.prototype.spectrum = function () {
        var t = fftTables(VIEW_N), re = t.re, im = t.im, main = this.view[0], sc = this.view[1];
        load(t, this.source.main, this.source.sc, this.pos);
        fft(t);
        for (var k = 0; k < VIEW_N / 2; k++) {
            var j = (VIEW_N - k) & (VIEW_N - 1);
            var a = re[k] + re[j], b = im[k] - im[j], c = im[k] + im[j], d = re[j] - re[k];
            main[k] = 0.5 * Math.sqrt(a * a + b * b);
            sc[k] = 0.5 * Math.sqrt(c * c + d * d);
        }
    };

    // seek(sec): rebuild the state at this time (rounded down to a hop)
    Model.prototype.seek = function (sec) {
        var at = this.wrap(Math.floor(sec * SR / HOP + 1e-6) * HOP);
        var hops = Math.max(2, Math.ceil(this.options.warm * SR / HOP));
        this.player.reset();
        this.pos = this.wrap(at - hops * HOP);
        this.run(hops);
        this.rest = 0;
        this.time = this.pos / SR;
        this.spectrum();
    };

    // advance(seconds): all hops of this time; after a long pause only the last MAX_STEP is processed
    Model.prototype.advance = function (seconds) {
        if (!this.source || !(seconds > 0)) return;
        this.rest += seconds * SR;
        var hops = Math.floor(this.rest / HOP + 1e-9);
        var limit = Math.ceil(MAX_STEP * SR / HOP);
        this.rest -= hops * HOP;
        if (hops > limit) {
            this.pos = this.wrap(this.pos + (hops - limit) * HOP);
            hops = limit;
        }
        this.run(hops);
        this.time = this.wrap(this.pos + this.rest) / SR;
        if (hops) this.spectrum();
    };

    // analyse(opts): levels and cuts at one time, from a fresh engine
    Model.prototype.analyse = function (opts) {
        var src = signals(opts.scene || (opts.main ? opts : this.source));
        var player = new Player();
        for (var name in (opts.params || {})) player.set(name, opts.params[name]);
        var warm = opts.warm !== undefined ? opts.warm : this.options.warm;
        var hops = Math.max(2, Math.ceil(warm * SR / HOP));
        var end = Math.floor((opts.time || 0) * SR / HOP + 1e-6) * HOP;
        var engine = player.engine;
        for (var i = hops - 1; i >= 1; i--) player.hop(src.main, src.sc, end - i * HOP);
        // the last frame is cut against the tables of the frame before it: copy them first
        var mainDb = new Float64Array(engine.data("mainLevelDbTab"));
        var weighted = new Float64Array(engine.data("scWeightedDbTab"));
        var tilt = engine.data("scTilt");
        var scDb = new Float64Array(BINS);
        for (var k = 0; k < BINS; k++) scDb[k] = weighted[k] - tilt[k];
        var scMax = engine.history("scMax"), scRawMax = engine.history("rawMax");
        player.hop(src.main, src.sc, end);
        return { disp: player.disp, mainDb: mainDb, scDb: scDb, scWeightedDb: weighted, scMax: scMax,
                 scRawMax: scRawMax, gain: new Float64Array(engine.data("gainTab")) };
    };

    var LN2 = Math.log(2);
    // controls whose value is a percentage of the Param
    var PERCENT = { smoothAmt: 1, focusAmt: 1, spaceAmt: 1, mixAmt: 1 };
    // controls sent to the Param of the same name unchanged
    var DIRECT = { deltaOn: 1, spreadOct: 1, attackMs: 1, releaseMs: 1, spaceAttackMs: 1, spaceReleaseMs: 1,
                   maxCutDb: 1, maxBoostDb: 1, outGainDb: 1, rangeLoHz: 1, rangeHiHz: 1 };

    // toEngine(id, v): the messages the patch makes of a control value
    function toEngine(id, v) {
        if (DIRECT[id]) return [[id, v]];
        if (PERCENT[id]) return [[id, v * 0.01]];
        if (id === "spaceFocusAmt") {
            return [["spaceNoneAtDb", 18 + 30 * (1 - v / 100)], ["spaceFullAtDb", 12 + 12 * (1 - v / 100)]];
        }
        if (id === "spaceWidthAmt") return [["spaceWidthOct", v * 0.0025]];
        var node = /^n([1-6])(On|Type|Freq|Amt|Q)$/.exec(id);
        if (!node) return [];
        if (node[2] === "Amt") return [[id, v * 0.01]];
        if (node[2] === "Q") {
            return [["n" + node[1] + "Width", 2 / LN2 * Math.log(0.5 / v + Math.sqrt(0.25 / (v * v) + 1))]];
        }
        return [[id, v]];
    }

    // fromEngine(name, v): the control and its value for a Param the views set
    function fromEngine(name, v) {
        if (DIRECT[name]) return [name, v];
        if (PERCENT[name]) return [name, v * 100];
        var node = /^n([1-6])(On|Type|Freq|Amt|Width)$/.exec(name);
        if (!node) return null;
        if (node[2] === "Amt") return [name, v * 100];
        if (node[2] === "Width") {
            var x = v * LN2 / 2;
            return ["n" + node[1] + "Q", 1 / (Math.exp(x) - Math.exp(-x))];
        }
        return [name, v];
    }

    root.DEMO_MODEL = { create: function () { return new Model(); }, toEngine: toEngine, fromEngine: fromEngine };
}(window));
