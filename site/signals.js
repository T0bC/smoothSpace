/*
 signals.js  --  window.DEMO_SIGNALS: the demo page's signal loops, synthesised in the browser

 WHAT   An array of scenes { id, label, text, main, sc }; get(id) returns one. main / sc are mono Float32Array loops of
        4 s at 48 kHz (192000 samples), sc is null for a scene without a sidechain. A signal is computed at its first
        access and kept.
 WHY    The page needs audio without any files; every partial, envelope and noise filter repeats with the loop, so it
        plays without a seam, and the same values come out in every run.
 USAGE  DEMO_SIGNALS.get("pad_lead").main
*/
"use strict";

(function (root) {
    var SR = 48000, SECONDS = 4, LEN = SR * SECONDS;
    var sineTab = null;

    // table(): one cycle of a sine with LEN points; partials with whole cycles per loop read it exactly
    function table() {
        if (!sineTab) {
            sineTab = new Float64Array(LEN);
            for (var i = 0; i < LEN; i++) sineTab[i] = Math.sin(2 * Math.PI * i / LEN);
        }
        return sineTab;
    }

    // random(seed): small deterministic generator, values in [-1, 1)
    function random(seed) {
        var s = seed >>> 0;
        return function () {
            s = (s + 0x6D2B79F5) >>> 0;
            var t = Math.imul(s ^ (s >>> 15), s | 1);
            t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
            return ((t ^ (t >>> 14)) >>> 0) / 2147483648 - 1;
        };
    }

    // noise(seed, level): pink-like noise that repeats with the loop
    function noise(seed, level) {
        var rnd = random(seed), white = new Float64Array(LEN), out = new Float64Array(LEN), i, pass;
        for (i = 0; i < LEN; i++) white[i] = rnd();
        var b0 = 0, b1 = 0, b2 = 0;
        for (pass = 0; pass < 2; pass++) {     // second pass: the filter state is that of a repeating loop
            for (i = 0; i < LEN; i++) {
                b0 = 0.99765 * b0 + white[i] * 0.0990460;
                b1 = 0.96300 * b1 + white[i] * 0.2965164;
                b2 = 0.57000 * b2 + white[i] * 1.0526913;
                out[i] = level * (b0 + b1 + b2 + white[i] * 0.1848);
            }
        }
        return out;
    }

    // tone(out, hz, amp, phase, swell, at): add a partial over the whole loop; hz is rounded to whole cycles per loop;
    // swell (0..1) is the depth of a once-per-loop level wave with its peak at `at` seconds
    function tone(out, hz, amp, phase, swell, at) {
        var tab = table();
        var step = Math.round(hz * SECONDS);
        var k = (Math.floor(phase * LEN) % LEN + LEN) % LEN;
        var w = (Math.floor((0.25 - (at || 0) / SECONDS) * LEN) + LEN) % LEN;
        var depth = swell || 0;
        for (var i = 0; i < LEN; i++) {
            out[i] += amp * (1 - depth + depth * tab[w]) * tab[k];
            k += step;
            if (k >= LEN) k -= LEN;
            if (++w === LEN) w = 0;
        }
    }

    // note(out, start, dur, hz, amps, gain): harmonics amps[h] of one note with raised-cosine attack and release
    function note(out, start, dur, hz, amps, gain) {
        var tab = table();
        var first = Math.round(start * SR), n = Math.round(dur * SR);
        var att = Math.round(0.008 * SR), rel = Math.round(0.05 * SR);
        for (var h = 0; h < amps.length; h++) {
            var step = hz * (h + 1) * SECONDS, a = gain * amps[h];
            for (var i = 0; i < n; i++) {
                var env = i < att ? 0.5 - 0.5 * Math.cos(Math.PI * i / att)
                    : (i > n - rel ? 0.5 - 0.5 * Math.cos(Math.PI * (n - i) / rel) : 1);
                out[(first + i) % LEN] += a * env * tab[Math.floor((step * i) % LEN)];
            }
        }
    }

    // normalise(x, peak): scale to the given peak level and return a Float32Array
    function normalise(x, peak) {
        var top = 0, i;
        for (i = 0; i < LEN; i++) top = Math.max(top, Math.abs(x[i]));
        var out = new Float32Array(LEN);
        for (i = 0; i < LEN; i++) out[i] = x[i] * peak / top;
        return out;
    }

    // pad(): detuned saw-like chord with three resonances that swell slowly
    function pad() {
        var x = noise(11, 0.002), rnd = random(12);     // a faint noise floor, so the spectrum has no holes
        var notes = [110, 164.75, 220, 277.25, 329.5];
        for (var n = 0; n < notes.length; n++) {
            for (var h = 1; h <= 24; h++) {
                var hz = notes[n] * h, amp = 0.16 / Math.pow(h, 1.05);
                tone(x, hz - 0.25, amp * 0.6, rnd());
                tone(x, hz + 0.5, amp * 0.6, rnd());
            }
        }
        tone(x, 420, 0.90, 0.1, 0.45, 1.0);
        tone(x, 1300, 0.60, 0.4, 0.45, 2.2);
        tone(x, 3100, 0.30, 0.7, 0.45, 3.3);
        return normalise(x, 0.125);
    }

    // lead(): mono melody with gaps
    function lead() {
        var x = new Float64Array(LEN);
        var amps = [1, 0.55, 0.4, 0.25, 0.18, 0.12, 0.09, 0.06];
        var tune = [[0.10, 0.45, 659.25], [0.70, 0.30, 784], [1.10, 0.50, 880], [2.05, 0.25, 587.25],
                    [2.40, 0.55, 698.5], [3.25, 0.45, 523.25]];
        for (var i = 0; i < tune.length; i++) note(x, tune[i][0], tune[i][1], tune[i][2], amps, 1);
        return normalise(x, 0.25);
    }

    // bass(): saw bass line (harmonics 1 / h) with gaps
    function bass() {
        var x = new Float64Array(LEN), amps = [];
        for (var h = 1; h <= 32; h++) amps.push(1 / h);
        var line = [[0.00, 0.35, 55], [0.50, 0.20, 55], [1.00, 0.35, 65.5], [1.50, 0.30, 49], [2.00, 0.35, 73.5],
                    [2.50, 0.20, 82.5], [3.00, 0.45, 61.75]];
        for (var i = 0; i < line.length; i++) note(x, line[i][0], line[i][1], line[i][2], amps, 1);
        return normalise(x, 0.3);
    }

    // ringing(): pink-like noise with drum hits that ring at three frequencies
    function ringing() {
        var x = noise(23, 0.035), rnd = random(24), i;
        // hits every half second; tails wrap round the loop
        var rings = [[420, 0.22, 0.20], [1300, 0.15, 0.16], [3100, 0.10, 0.12]];
        for (var hit = 0; hit < 8; hit++) {
            var at = Math.round(hit * 0.5 * SR), kick = hit % 2 === 0;
            var phase = 0;
            for (i = 0; i < 0.4 * SR; i++) {
                var t = i / SR, v;
                if (kick) {
                    phase += 2 * Math.PI * (50 + 90 * Math.exp(-t / 0.03)) / SR;
                    v = 0.5 * Math.sin(phase) * Math.exp(-t / 0.09);
                } else {
                    v = 0.25 * rnd() * Math.exp(-t / 0.04);
                }
                for (var r = 0; r < rings.length; r++) {
                    v += rings[r][1] * Math.sin(2 * Math.PI * rings[r][0] * t) * Math.exp(-t / rings[r][2]);
                }
                x[(at + i) % LEN] += v * Math.min(1, i / 48) * Math.min(1, (0.4 * SR - i) / 960);
            }
        }
        return normalise(x, 0.25);
    }

    var made = {};

    // once(key, make): the signal of `key`, computed on first use
    function once(key, make) {
        if (!made[key]) made[key] = make();
        return made[key];
    }

    // scene(id, label, text, main, sc): one entry with lazily computed signals (sc = null: no sidechain)
    function scene(id, label, text, main, sc) {
        var s = { id: id, label: label, text: text };
        Object.defineProperty(s, "main", { enumerable: true, get: function () { return once(main[0], main[1]); } });
        Object.defineProperty(s, "sc", { enumerable: true, get: function () { return sc ? once(sc[0], sc[1]) : null; } });
        return s;
    }

    var scenes = [
        scene("pad_lead", "Pad + lead", "A pad chord that rings in places, with a lead on the sidechain. Turn Space up and watch the violet area dip deeper where the lead plays.",
              ["pad", pad], ["lead", lead]),
        scene("pad_bass", "Pad + bass", "The same pad, now with a saw bass on the sidechain. Watch the violet area reach down into the lows, where the bass and its overtones are.",
              ["pad", pad], ["bass", bass]),
        scene("ringing", "Ringing drums", "Noisy drums whose hits ring at three pitches. There is no sidechain, so this one is for Smooth: turn it up and watch it go after the ringing.",
              ["ringing", ringing], null)
    ];

    // get(id): the scene with this id, or undefined
    scenes.get = function (id) {
        for (var i = 0; i < scenes.length; i++) if (scenes[i].id === id) return scenes[i];
        return undefined;
    };

    root.DEMO_SIGNALS = scenes;
}(window));
