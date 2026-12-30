/*
 fixtures.js  --  synthetic meta, engine display and view FFT buffers for the view tests

 WHAT   Builds what the engine writes: the meta buffer (16 frames: 0..3 = peak main L / R and sidechain L / R,
        linear; 4 = sample rate) as TEST.store.m, the display buffer (1025 bins of the 2048-point FFT x 4 channels:
        reference dB, Smooth cut dB, Space cut dB, ducking dB = the Space cut here) as TEST.store.d and the view FFT magnitudes (4096 bins; channel 1
        main, 2 sidechain) as TEST.store.v. FX.setMeta(o) takes dB values; FX.setSpec(o) builds a synthetic pink-like
        spectrum with optional resonance, boost, Space cut and level offset. The shape is defined in Hz; o.sr places
        it on the bins (display bin k = k x sr / 2048, view bin k = k x sr / 8192; default 48000).
 WHY    The view is tested against fixed inputs so any change in its drawing output shows up. No random numbers:
        every run gives identical data.

 Globals: FX = { reset, setMeta, setSpec, lin } (needs TEST from mocks.js).
*/

var FX = (function () {
    var FRAMES = 16, BANDS = 60, BINS = 4096, DISP = 1025;

    // magOf(db): flat magnitude per bin of the 8192-point FFT that the view shows at this level (window of 9.6 bins)
    function magOf(db) { return db <= -120 ? 0 : Math.sqrt(1.5 * 2048 * 2048 / 9.6) * Math.pow(10, db / 20); }

    // atHz(a, hz): value of a 60-step log-frequency shape (20 Hz .. 20 kHz) at hz
    function atHz(a, hz) {
        var u = Math.log(Math.max(1, hz) / 20) / Math.log(1000) * BANDS - 0.5;
        u = Math.max(0, Math.min(BANDS - 1, u));
        var i = Math.min(BANDS - 2, Math.floor(u));
        return a[i] + (u - i) * (a[i + 1] - a[i]);
    }

    // reset(): fresh zeroed meta, display and view buffers (before any audio runs)
    function reset() {
        TEST.store.m = { frames: FRAMES, chans: 1, d: [new Float64Array(FRAMES)] };
        TEST.store.d = { frames: DISP, chans: 4, d: [new Float64Array(DISP), new Float64Array(DISP), new Float64Array(DISP), new Float64Array(DISP)] };
        TEST.store.v = { frames: BINS, chans: 2, d: [new Float64Array(BINS), new Float64Array(BINS)] };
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

    // setSpec(o): o = {level, peak: band 0..59, cut, boost: band, space: band, silence, sr}; cuts in dB
    function setSpec(o) {
        o = o || {};
        var L = [], S = [], rs = [], rp = [], sc = [], i, k;
        for (i = 0; i < BANDS; i++) {
            L[i] = o.silence ? -120 : -24 - 0.3 * i + (o.level || 0); S[i] = o.silence ? -121 : L[i]; rs[i] = 0; rp[i] = 0; sc[i] = -120;
            if (o.silence) continue;
            if (o.peak !== undefined) { L[i] += 12 * bump(i, o.peak, 1.5); rs[i] += (o.cut || 0) * bump(i, o.peak, 1.5); }
            if (o.boost !== undefined) { L[i] -= 8 * bump(i, o.boost, 2); rs[i] -= 4 * bump(i, o.boost, 2); }
            if (o.space !== undefined) { rp[i] = 6 * bump(i, o.space, 6); sc[i] = -30 - 1.5 * Math.abs(i - o.space); }
        }
        var d = TEST.store.d.d, v = TEST.store.v.d, sr = o.sr || 48000;
        for (k = 0; k < DISP; k++) {
            var f = k * sr / 2048;
            d[0][k] = atHz(S, f); d[1][k] = atHz(rs, f); d[2][k] = atHz(rp, f); d[3][k] = atHz(rp, f);
        }
        for (k = 0; k < BINS; k++) {
            v[0][k] = magOf(atHz(L, k * sr / 8192));
            v[1][k] = magOf(atHz(sc, k * sr / 8192));
        }
    }

    return { reset: reset, setMeta: setMeta, setSpec: setSpec, lin: lin };
})();
