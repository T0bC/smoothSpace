"""Compare today's 60-band engine model with per-bin threshold candidates; writes out/bincurve.md and out/bincurve.png.

Run: conda run -n m4l-dev python test/sim/smothe_bincurve_study.py
"""
from pathlib import Path

import numpy as np
from scipy.signal import lfilter

import smothe_bincurve as bc
import smothe_dsp as sd
import smothe_signals as sg
from smothe_metrics import preecho_ms

FS = 48000.0
OUT = Path(__file__).parent / 'out'
DUR = 4.0
CHORD = [110.0, 164.81, 220.0, 277.18]
RES = 660.0                                                          # 6th harmonic of 110 Hz


def additive_pad(dur=DUR):
    """Chord of 1/h harmonics up to 7 kHz, two voices +-4 cents (light chorus). -> (x, partial frequencies)."""
    n = int(dur * FS); t = np.arange(n) / FS
    rng = np.random.default_rng(21)
    x = np.zeros((n, 2)); fr = []
    for f0 in CHORD:
        for h in range(1, int(7000 / f0) + 1):
            fr.append(f0 * h)
            for cents, pan in [(-4, 0.35), (4, 0.65)]:
                v = np.sin(2 * np.pi * f0 * h * 2 ** (cents / 1200) * t + rng.uniform(0, 2 * np.pi)) / h
                x[:, 0] += v * (1 - pan); x[:, 1] += v * pan
    return sg._norm(x, 0.5), np.array(fr)


def saw_chord(dur=DUR):
    """Saw chord through a gently (Q 0.7) moving low-pass. -> (x, partial frequencies)."""
    n = int(dur * FS); t = np.arange(n) / FS
    rng = np.random.default_rng(8)
    x = np.zeros((n, 2)); fr = []
    for f0 in CHORD:
        for cents, pan in [(-5, 0.3), (5, 0.7)]:
            v = 2 * ((f0 * 2 ** (cents / 1200) * t + rng.uniform()) % 1.0) - 1
            x[:, 0] += v * (1 - pan); x[:, 1] += v * pan
        fr += [f0 * h for h in range(1, int(5000 / f0) + 1)]
    return sg._norm(sg._lp_sweep(x, 800.0, 3000.0, 0.3, 0.7), 0.5), np.array(fr)


def bass_line(dur=DUR):
    """Saw bass, new note every 0.5 s, low-passed."""
    n = int(dur * FS); t = np.arange(n) / FS
    notes = np.array([55.0, 55.0, 82.41, 73.42])[(t / 0.5).astype(int) % 4]
    x = 2 * ((np.cumsum(notes) / FS) % 1.0) - 1
    b = [0.08]; a = [1, -0.92]
    y = lfilter(b, a, x)
    return sg._norm(np.stack([y, y], 1), 0.5)


def peaked(x, f0=RES, gain=12.0, bw=0.15):
    b, a = sd.peaking_coeffs(f0, gain, bw, FS)
    return lfilter(b, a, x, axis=0)


def tones():
    """Six equal sines an octave apart."""
    t = np.arange(int(DUR * FS)) / FS
    fr = np.array([170.0, 340.0, 680.0, 1360.0, 2720.0, 5440.0])
    x = sum(np.sin(2 * np.pi * f * t) for f in fr)
    return sg._norm(np.stack([x, x], 1), 0.5), fr


def pink():
    rng = np.random.default_rng(4)
    n = int(DUR * FS)
    return np.stack([sg.pink_noise(n, rng), sg.pink_noise(n, rng)], 1)


# ------------------------------------------------------------ the engines

def old_run(x, smooth=1.0):
    """Comparison model: 60-band filter bank, exclusion reference, notches, look-ahead gain (smothe_dsp)."""
    cfg = sd.Cfg()
    prm = sd.Params(smooth=smooth, notches=True, nodes=[])
    L = sd.analyse(x, cfg)
    c = sd.control_run(L, np.full_like(L, -120.0), cfg, prm)
    return dict(y=sd.apply_precise(x, c['r'], cfg, c.get('notches')), S=c['S'], L=L)


NEW = {'plain (no exclusion)': dict(kind='plain'),
       'env': dict(kind='env'),
       'env+clip': dict(kind='env_clip'),
       'env+clip-2dB (rec.)': dict(kind='env_clip', offset_db=2.0),
       'rec. lag0': dict(kind='env_clip', offset_db=2.0, lag=0),
       'rec. 4096': dict(kind='env_clip', offset_db=2.0, n=4096)}


def engines(x, smooth=1.0):
    yield 'today', old_run(x, smooth)
    for name, kw in NEW.items():
        yield name, bc.run(x, smooth=smooth, **kw)


# ------------------------------------------------------------ metrics

def stft_power(x, n=4096):
    """Frame powers (F, bins) of the mid signal, hop n / 4."""
    f = np.lib.stride_tricks.sliding_window_view(x.mean(1), n)[::n // 4]
    return np.abs(np.fft.rfft(f * np.hanning(n))) ** 2


def partial_gains(x, y, freqs):
    """Per frame and partial: level change (dB) of the +-2 bins around the partial, output re delayed input."""
    a = stft_power(x[int(FS):len(x) - bc.LAT])
    b = stft_power(y[int(FS) + bc.LAT:])
    k = np.round(np.asarray(freqs) / (FS / 4096)).astype(int)
    pa = sum(a[:, k + j] for j in range(-2, 3))
    pb = sum(b[:, k + j] for j in range(-2, 3))
    return 10 * np.log10(pb / pa), pa.mean(0)


def cut_stats(x, y, freqs):
    """(power-weighted mean cut, 95th percentile cut, gain ripple std) over the partials, dB."""
    g, p = partial_gains(x, y, freqs)
    keep = p > p.max() * 1e-4
    cut = -g.mean(0)
    return (float(np.sum(cut[keep] * p[keep]) / p[keep].sum()), float(np.percentile(cut[keep], 95)),
            float(np.mean(g.std(0)[keep])))


def broadband_cut(x, y):
    a = x[int(FS):len(x) - bc.LAT]; b = y[int(FS) + bc.LAT:]
    return float(10 * np.log10(np.mean(a ** 2) / np.mean(b ** 2)))


def ref_on_bins(name, res):
    """Long-term threshold of an engine on 2048-FFT bins, in sine-peak dB (second half of the signal)."""
    S = res['S'][len(res['S']) // 2:].mean(0)
    f = np.arange(1025) * FS / 2048
    if name == 'today':                                              # band mean-square -> sine peak: +3.01 dB
        cfg = sd.Cfg()
        return np.interp(np.log2(np.maximum(f, 1)), np.log2(sd.band_centres(cfg)), S) + 3.01
    if len(S) != 1025:
        S = S[::(len(S) - 1) // 1024]
    return S                                                         # already sine-peak dB


def envelope_of(x):
    """Independent spectrum envelope: long-term peak-bin sine level, straight lines in log f through the
    largest peak of each 1/3 octave. -> (envelope on 2048-FFT bins, spectrum)."""
    fr = np.lib.stride_tricks.sliding_window_view(x.mean(1), 2048)[::512]
    w = bc.window(2048)
    P = (np.abs(np.fft.rfft(fr * w)) ** 2).mean(0)
    L = 10 * np.log10(P / (w.sum() / 2) ** 2 + 1e-20)
    f = np.arange(1025) * FS / 2048
    pts = []
    for lo in 80.0 * 2 ** (np.arange(22) / 3):
        k = np.nonzero((f >= lo) & (f < lo * 2 ** (1 / 3)))[0]
        if len(k):
            j = k[np.argmax(L[k])]
            pts.append((np.log2(f[j]), L[j]))
    p = np.array(sorted(set(pts)))
    return np.interp(np.log2(np.maximum(f, 1)), p[:, 0], p[:, 1]), L


def shape_stats(name, res, x, peak_hz=None):
    """(dip under the strongest peak, mean |threshold - envelope| 100 Hz..6 kHz)."""
    env, L = envelope_of(x)
    S = ref_on_bins(name, res)
    f = np.arange(1025) * FS / 2048
    band = (f >= 100) & (f <= 6000)
    fp = peak_hz or f[band][np.argmax(L[band])]
    k = int(round(fp * 2048 / FS))
    lo, hi = int(round(fp * 2 ** (-1 / 4) * 2048 / FS)), int(round(fp * 2 ** (1 / 4) * 2048 / FS))
    dip = max(0.0, min(S[lo], S[hi]) - S[k])
    logf = np.geomspace(100, 6000, 300)
    return float(dip), float(np.mean(np.abs(np.interp(logf, f, S) - np.interp(logf, f, env))))


def kick_stats(x, y):
    """(pre-echo ms before the first later kick onset, level change of its first 15 ms, dB)."""
    on = int(FS)                                                     # beat 2 at 120 bpm x 2
    a = x[on:on + 720]; b = y[on + bc.LAT:on + bc.LAT + 720]
    seg = y[on + bc.LAT - 4800: on + bc.LAT + 4800, 0]
    return preecho_ms(seg, 4800, FS, thr_db=-40.0, max_ms=40.0), float(10 * np.log10(np.sum(b ** 2) / np.sum(a ** 2)))


def onset_ms():
    """Time from the onset of a 660 Hz tone (over -40 dB pink noise) until the realised cut reaches half its final value."""
    n = int(2 * FS); on = int(FS)
    x = pink()[:n] * 0.1
    tone = 0.3 * np.sin(2 * np.pi * RES * np.arange(n - on) / FS)
    x[on:] += tone[:, None]
    out = {}
    for name, r in engines(x):
        t = np.arange(n - bc.LAT - on) / FS
        osc = np.exp(-2j * np.pi * RES * t)
        win = np.hanning(480)
        a = np.abs(np.convolve(x[on:n - bc.LAT, 0] * osc, win, 'same'))
        b = np.abs(np.convolve(r['y'][on + bc.LAT:, 0] * osc, win, 'same'))
        g = -20 * np.log10(b[240:-240] / a[240:-240])
        final = np.mean(g[int(0.3 * FS):int(0.6 * FS)])
        out[name] = 1000 * (240 + np.argmax(g >= 0.5 * final)) / FS
    return out


def main():
    pad, fp = additive_pad()
    saw, fs_ = saw_chord()
    res = peaked(pad)
    ton, ft = tones()
    pk = pink()
    pkres = peaked(pk, 1000.0, 12.0, 0.3)
    voc = sg.vocal(DUR)
    bass = bass_line()
    kick = sg.kick_bass(DUR)[1]
    others = fp[np.abs(np.log2(fp / RES)) > 0.25]
    voc_f = 120.0 * np.arange(1, 30)
    table = {}
    keep = {}
    for label, x in [('pad', pad), ('saw', saw), ('res', res), ('tones', ton), ('pink', pk), ('pinkres', pkres),
                     ('vocal', voc), ('bass', bass), ('kick', kick)]:
        for name, r in engines(x):
            row = table.setdefault(name, {})
            y = r['y']
            if label in ('pad', 'saw'):
                f = fp if label == 'pad' else fs_
                row[label + ' cut mean/p95'] = '%.1f/%.1f' % cut_stats(x, y, f)[:2]
                row[label + ' ripple'] = '%.2f' % cut_stats(x, y, f)[2]
                dip, fl = shape_stats(name, r, x)
                row[label + ' dip/flank'] = '%.1f/%.1f' % (dip, fl)
            elif label == 'res':
                g, _ = partial_gains(x, y, [RES])
                row['res cut'] = '%.1f' % -g.mean()
                row['res others'] = '%.1f' % cut_stats(x, y, others)[0]
                row['res dip'] = '%.1f' % shape_stats(name, r, x, RES)[0]
            elif label == 'tones':
                row['tones cut'] = '%.1f' % cut_stats(x, y, ft)[0]
            elif label == 'pink':
                row['pink cut'] = '%.2f' % broadband_cut(x, y)
            elif label == 'pinkres':
                g, _ = partial_gains(x, y, FS / 4096 * np.arange(80, 92, 3))
                row['pinkres cut'] = '%.1f' % -g.mean()
            elif label == 'vocal':
                row['vocal cut'] = '%.1f' % broadband_cut(x, y)
            elif label == 'bass':
                row['bass cut'] = '%.1f' % broadband_cut(x, y)
            else:
                row['kick pre ms/onset dB'] = '%.0f/%.1f' % kick_stats(x, y)
            if label in ('pad', 'res'):
                keep[(label, name)] = r
        print(label, 'done', flush=True)
    for name, ms in onset_ms().items():
        table[name]['tone onset: ms to half cut'] = '%.0f' % ms
    names = list(table)
    lines = ['| metric | ' + ' | '.join(names) + ' |', '|---' * (len(names) + 1) + '|']
    for m in table[names[0]]:
        lines.append('| %s | ' % m + ' | '.join(table[n][m] for n in names) + ' |')
    (OUT / 'bincurve.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    plot({'pad': pad, 'res': res}, keep)


def plot(sigs, keep):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    f = np.arange(1025) * FS / 2048
    fig, ax = plt.subplots(2, 2, figsize=(15, 8), sharex=True, gridspec_kw={'height_ratios': [2, 1]})
    cols = {'today': '#d62728', 'plain (no exclusion)': '#999999', 'env+clip': '#2ca02c', 'env+clip-2dB (rec.)': '#1f77b4'}
    for c, (label, title) in enumerate([('pad', 'additive pad'), ('res', 'pad + 12 dB resonance at 660 Hz')]):
        x = sigs[label]
        env, L = envelope_of(x)
        ax[0, c].semilogx(f[1:], L[1:], color='k', lw=0.8, label='input spectrum (2048)')
        for name, col in cols.items():
            r = keep[(label, name)]
            ax[0, c].semilogx(f[1:], ref_on_bins(name, r)[1:], color=col, lw=1.4, label='threshold ' + name)
            # realised gain: long-term output / input level per bin, shown where the input has content
            a = envelope_of(x[int(FS):len(x) - bc.LAT])[1]
            b = envelope_of(r['y'][int(FS) + bc.LAT:])[1]
            g = np.where(a > a.max() - 60, b - a, np.nan)
            ax[1, c].semilogx(f[1:], g[1:], color=col, lw=1.0)
        ax[0, c].set_title(title); ax[0, c].set_xlim(60, 8000); ax[0, c].set_ylim(-85, 0)
        ax[1, c].set_ylim(-13, 1); ax[1, c].set_xlabel('Hz'); ax[1, c].grid(alpha=0.3); ax[0, c].grid(alpha=0.3)
    ax[0, 0].set_ylabel('dB (sine peak)'); ax[1, 0].set_ylabel('realised cut dB'); ax[0, 0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / 'bincurve.png', dpi=110)


if __name__ == '__main__':
    main()
