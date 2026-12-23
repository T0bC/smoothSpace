/*
 fixtures.js  --  synthetic meta and spec buffers for the view tests

 WHAT   Builds what gen~ writes: the meta buffer (16 frames x 1 channel: frame 0..3 = peak main L / main R /
        sidechain L / R, linear; frame 4 = sample rate) as TEST.store.m, and the spec buffer (360 frames: 60 bands x
        6 fields L, S, r_smooth, r_space, Lsc, w) as TEST.store.s. FX.setMeta(o) takes dB values; FX.setSpec(o)
        builds a synthetic pink-like spectrum with optional resonance, boost, Space cut and level offset.
 WHY    The view is tested against fixed inputs so any change in its drawing output shows up. No random numbers:
        every run gives identical data.

 Globals: FX = { reset, setMeta, setSpec, lin } (needs TEST from mocks.js).
*/

var FX = (function () {
    var FRAMES = 16, BANDS = 60;

    // reset(): fresh zeroed meta buffer "m" and spec buffer "s" (before any audio runs)
    function reset() {
        TEST.store.m = { frames: FRAMES, chans: 1, d: [new Float64Array(FRAMES)] };
        TEST.store.s = { frames: BANDS * 6, chans: 1, d: [new Float64Array(BANDS * 6)] };
    }

    // lin(db): dB -> linear amplitude (null / -Infinity -> 0)
    function lin(db) {
        return (db === null || db === -Infinity) ? 0 : Math.pow(10, db / 20);
    }

    // setMeta(o): o = {mainL, mainR, scL, scR} in dB (omitted = silence), o.sr = sample rate (default 48000)
    function setMeta(o) {
        var d = TEST.store.m.d[0];
        d[0] = lin(o.mainL === undefined ? null : o.mainL);
        d[1] = lin(o.mainR === undefined ? null : o.mainR);
        d[2] = lin(o.scL === undefined ? null : o.scL);
        d[3] = lin(o.scR === undefined ? null : o.scR);
        d[4] = o.sr || 48000;
    }

    // bump(i, centre, width): bell weight of band i around band `centre`
    function bump(i, centre, width) { var d = (i - centre) / width; return Math.exp(-0.5 * d * d); }

    // setSpec(o): o = {level, peak: band, cut, boost: band, space, silence}; cuts in dB
    function setSpec(o) {
        o = o || {};
        var d = TEST.store.s.d[0];
        for (var i = 0; i < BANDS; i++) {
            var L = o.silence ? -120 : -24 - 0.3 * i + (o.level || 0), S = L, rs = 0, rp = 0, lsc = -120;
            if (!o.silence && o.peak !== undefined) { L += 12 * bump(i, o.peak, 1.5); rs += (o.cut || 0) * bump(i, o.peak, 1.5); }
            if (!o.silence && o.boost !== undefined) { L -= 8 * bump(i, o.boost, 2); rs -= 4 * bump(i, o.boost, 2); }
            if (!o.silence && o.space !== undefined) { rp = 6 * bump(i, o.space, 6); lsc = -30 - 1.5 * Math.abs(i - o.space); }
            d.set([L, S, rs, rp, lsc, 1], i * 6);
        }
    }

    return { reset: reset, setMeta: setMeta, setSpec: setSpec, lin: lin };
})();
