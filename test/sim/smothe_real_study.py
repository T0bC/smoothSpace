"""Today's engine vs per-bin threshold on a real pad, and Space rules with a real bass as sidechain.

Run: SMOTHE_MATERIAL=<folder with pad_/bass_dry_120bpm_bar20.wav> conda run -n m4l-dev python test/sim/smothe_real_study.py
Writes out/real.md, out/real.png and listening files into <folder>/listen/.
"""
import os
from pathlib import Path

import numpy as np
from scipy.io import wavfile

import smothe_bincurve as bc
import smothe_bincurve_study as st
import smothe_dsp as sd
import smothe_real as sr

FS = 48000.0
OUT = Path(__file__).parent / 'out'
MAT = Path(os.environ['SMOTHE_MATERIAL'])
END, A = int(16 * FS), int(2 * FS)                                   # loop end; analysis skips the first bar
CFG = sd.Cfg()
OFFS = {'0': 0.0, '-1': 1.0, '-2 (REC)': 2.0, '-3': 3.0}             # label -> bc offset_db (threshold lowered)


def load(name):
    fs, x = wavfile.read(MAT / (name + '_dry_120bpm_bar20.wav'))
    assert fs == FS
    return x[:END + bc.LAT].astype(float) / 2 ** 31


def aligned(x, y):
    return x[A:END], y[A + bc.LAT:END + bc.LAT]


def gain_track(a, b, win=960, lo=0, hi=None):
    """Level change in dB per 20 ms (optionally only the FFT band lo..hi Hz)."""
    def p(x):
        fr = np.lib.stride_tricks.sliding_window_view(x.mean(1), 2048)[::win]
        P = np.abs(np.fft.rfft(fr * np.hanning(2048))) ** 2
        f = np.arange(1025) * FS / 2048
        return P[:, (f >= lo) & (f <= (hi or FS))].sum(1)
    return 10 * np.log10(p(b) / p(a))


def partials(x):
    """Pad partials: long-term peaks within 35 dB of the strongest, Hz, and their level."""
    n = 16384
    fr = np.lib.stride_tricks.sliding_window_view(x[A:END].mean(1), n)[::n // 4] * np.hanning(n)
    L = 10 * np.log10((np.abs(np.fft.rfft(fr)) ** 2).mean(0) + 1e-20)
    pk = [k for k in range(20, len(L) - 8) if L[k] == L[k - 7:k + 8].max() and L[k] > L.max() - 35]
    return np.array(pk) * FS / n, L[pk]


def smooth_metrics(x, y, freqs, top):
    a, b = aligned(x, y)
    mean, p95, ripple = st.cut_stats(x[:END + bc.LAT], y[:END + bc.LAT], freqs)
    g, _ = st.partial_gains(x, y, [top])
    bt = -gain_track(a, b)
    t = (np.arange(len(bt)) * 960 / FS) % 2.0
    return dict(mean=mean, p95=p95, ripple=ripple, top=float(-g.mean()), topmax=float(np.percentile(-g, 99)),
                loud=sr.loudness(b) - sr.loudness(a), barstart=float(bt[t < 0.15].mean()), rest=float(bt[t >= 0.15].mean()),
                swing=float(np.percentile(bt, 95) - np.percentile(bt, 5)))


def today_smooth(x, L, smooth, focus):
    prm = sd.Params(smooth=smooth, focus=focus, notches=True, nodes=[])
    c = sd.control_run(L, np.full_like(L, -120.0), CFG, prm)
    return sd.apply_precise(x, c['r'], CFG, c.get('notches')), c['S']


def new_smooth(x, L, S, smooth, off):
    return bc.apply_gains(x, bc.cuts(L, S - off, smooth))


def smooth_study(pad, lines, keep):
    freqs, lv = partials(pad)
    top = freqs[np.argmax(lv)]
    res = sr.resonances(pad[A:END].mean(1))
    lines.append('partials %d, strongest %.0f Hz; partials >= 6 dB over neighbours: %s' %
                 (len(freqs), top, ', '.join('%.0f Hz +%.0f' % r for r in res) or 'none'))
    added = st.peaked(pad, 990.0, 12.0, 0.15)
    lines.append('\n| pad | engine | smooth/focus | mean | p95 | strongest note (p99) | ripple | swing | bar start/rest | loudness | added res cut |')
    lines.append('|' + '---|' * 11)
    data = {}
    for k, x in [('dry', pad), ('res', added)]:
        L60, Lb = sd.analyse(x, CFG), bc.spectrum_levels(x)
        E = bc.env_grid(Lb)
        data[k] = (x, L60, Lb, {f: bc.to_bins(bc.reference(E, 1.0, f)) for f in (0.5, 1.0)})
    for smooth in (0.5, 1.0):
        for focus in (0.5, 1.0):
            for name in ['today'] + list(OFFS):
                row = {}
                for k, (x, L60, Lb, S) in data.items():
                    if name == 'today':
                        y, thr = today_smooth(x, L60, smooth, focus)
                    else:
                        y, thr = new_smooth(x, Lb, S[focus], smooth, OFFS[name]), S[focus] - OFFS[name]
                    if k == 'dry':
                        row = smooth_metrics(x, y, freqs, top)
                    else:
                        g, _ = st.partial_gains(x, y, [990.0])
                        row['res'] = float(-g.mean())
                    if focus == 0.5:
                        keep[(k, name, smooth)] = (y, thr)
                lines.append('| pad | %s | %d/%d | %.1f | %.1f | %.1f (%.1f) | %.2f | %.1f | %.1f/%.1f | %+.1f | %.1f |' % (
                    name, smooth * 100, focus * 100, row['mean'], row['p95'], row['top'], row['topmax'], row['ripple'],
                    row['swing'], row['barstart'], row['rest'], row['loud'], row['res']))
                print(lines[-1], flush=True)


def space_cuts(Lsc, L, act, space):
    r = sd.ar_filter(space * 12.0 * act, 10.0, 100.0, CFG.K, FS)
    return np.clip(r, 0, 12.0)


RULES = {'today (abs -70..-40)': lambda Lsc, L: sd.space_f(Lsc, L),
         'selfmax 24/9': lambda Lsc, L: sr.act_selfmax(Lsc, L, 24.0, 9.0),
         'selfmax 18/6': lambda Lsc, L: sr.act_selfmax(Lsc, L, 18.0, 6.0),
         'vs pad -12..+6': lambda Lsc, L: sr.act_vsmain(Lsc, L, -12.0, 6.0)}


def space_study(pad, bass, lines, keep):
    L, Lsc = sd.analyse(pad, CFG), sd.analyse(bass, CFG)
    a, b0 = pad[A:END], bass[A:END]
    fc, Pp = sr.third_oct(a)
    _, Pb = sr.third_oct(b0)
    br = 10 * np.log10(Pb / Pb.max())
    main, weak = br > -12, br < -24
    keep['bands'] = (fc, Pp, Pb)
    bandsw = sd.band_centres(CFG)
    sc_long = L_long = None
    Lb_rel = 10 * np.log10(np.mean(10 ** (Lsc[len(Lsc) // 8:] / 10), 0))
    act = sd.space_f(Lsc, L)[len(L) // 8:].mean(0)
    far = Lb_rel < Lb_rel.max() - 24
    lines.append('\ntoday: mean activity in the %d bands where the bass is > 24 dB under its max: %.2f; bands with activity > 0.5: %d of 60'
                 % (far.sum(), act[far].mean(), (act > 0.5).sum()))
    lines.append('bass third octaves within 12 dB of max: %s' % ', '.join('%.0f' % f for f in fc[main]))
    lines.append('pad energy share: bass-main bands %.0f %%, bass-weak bands %.0f %%' %
                 (100 * Pp[main].sum() / Pp.sum(), 100 * Pp[weak].sum() / Pp.sum()))
    lines.append('\n| rule | space | cut main | cut mid | cut weak | share of removed energy in main/mid/weak | pad loudness | gain std all / 180-280 Hz |')
    lines.append('|' + '---|' * 8)
    per = {}
    for space in (0.43, 1.0):
        for name in list(RULES) + ['fft selfmax 24/9', 'fft selfmax 18/12']:
            if name in RULES:
                y = sd.apply_precise(pad, space_cuts(Lsc, L, RULES[name](Lsc, L), space), CFG)
            else:
                zero, full = map(float, name.split()[-1].split('/'))
                y = bc.apply_gains(pad, sr.space_bins(bass, pad, space, zero_db=zero, full_db=full,
                                                         width_oct=1 / 12)   # widened sidechain peaks)
            _, b = aligned(pad, y)
            _, Po = sr.third_oct(b)
            cut = lambda m: 10 * np.log10(Pp[m].sum() / Po[m].sum())
            rem = np.maximum(Pp - Po, 0)
            mid = ~main & ~weak
            lines.append('| %s | %d | %.1f | %.1f | %.1f | %.0f/%.0f/%.0f %% | %+.1f | %.2f / %.2f |' % (
                name, round(space * 100), cut(main), cut(mid), cut(weak),
                *[100 * rem[m].sum() / rem.sum() for m in (main, mid, weak)],
                sr.loudness(b) - sr.loudness(a), gain_track(a, b).std(), gain_track(a, b, lo=180, hi=280).std()))
            print(lines[-1], flush=True)
            per[(name, space)] = 10 * np.log10(Pp / Po)
            keep[('space', name, space)] = y
    lines.append('\n| Hz | bass rel dB | pad/bass dry | ' + ' | '.join('%s: cut (ratio)' % n for n, s in per if s == 1.0) + ' |')
    lines.append('|' + '---|' * (3 + len(per) // 2))
    for i, f in enumerate(fc[:19]):
        r = 10 * np.log10(Pp[i] / Pb[i])
        lines.append('| %.0f | %.0f | %+.0f | ' % (f, br[i], r) +
                     ' | '.join('%.1f (%+.0f)' % (v[i], r - v[i]) for (n, s), v in per.items() if s == 1.0) + ' |')
    keep['per'] = per


def listen(pad, bass, keep, new_smooth_name, new_space_name):
    d = MAT / 'listen'
    d.mkdir(exist_ok=True)
    cut = lambda y: y[bc.LAT:END + bc.LAT]
    dry = pad[:END]
    solo = sr.level_match({'pad_dry': dry, 'pad_smooth50_today': cut(keep[('dry', 'today', 0.5)][0]),
                           'pad_smooth50_new': cut(keep[('dry', new_smooth_name, 0.5)][0])}, 'pad_dry')
    mix = sr.level_match({'pad_plus_bass_dry': dry + bass[:END],
                          'pad_plus_bass_space100_today': cut(keep[('space', 'today (abs -70..-40)', 1.0)]) + bass[:END],
                          'pad_plus_bass_space100_new': cut(keep[('space', new_space_name, 1.0)]) + bass[:END]},
                         'pad_plus_bass_dry')
    for name, x in {**solo, **mix}.items():
        sr.write_wav24(d / (name + '.wav'), x)
        print(name, 'peak %.1f dBFS, %.2f LKFS' % (20 * np.log10(np.abs(x).max()), sr.loudness(x)))


def plot(pad, bass, keep, new_smooth_name, new_space_name):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    f = np.arange(1025) * FS / 2048
    fig, ax = plt.subplots(4, 1, figsize=(13, 15))
    w = bc.window(2048)
    def spec(x):
        fr = np.lib.stride_tricks.sliding_window_view(x[A:END].mean(1), 2048)[::512] * w
        return 10 * np.log10((np.abs(np.fft.rfft(fr)) ** 2).mean(0) / (w.sum() / 2) ** 2 + 1e-20)
    Lp = spec(pad)
    cols = {'today': '#d62728', '0': '#2ca02c', '-1': '#17becf', '-2 (REC)': '#1f77b4', '-3': '#9467bd'}
    ax[0].semilogx(f[1:], Lp[1:], 'k', lw=0.8, label='pad spectrum')
    for name, c in cols.items():
        y, thr = keep[('dry', name, 0.5)]
        S = thr[len(thr) // 8:].mean(0)
        if name == 'today':
            S = np.interp(np.log2(np.maximum(f, 1)), np.log2(sd.band_centres(CFG)), S) + 3.01
        ax[0].semilogx(f[1:], S[1:], color=c, lw=1.2, label='threshold ' + name)
        yl = spec(y[bc.LAT:])
        ax[1].semilogx(f[1:], np.where(Lp > Lp.max() - 45, yl - Lp, np.nan)[1:], color=c, lw=1.1, label=name)
    ax[0].set(ylim=(-90, -10), title='Smooth: pad spectrum and long-term thresholds (focus 50)', ylabel='dB')
    ax[1].set(ylim=(-8, 0.5), title='Smooth 50 / focus 50: realised cut where the pad has content', ylabel='dB')
    ax[2].semilogx(f[1:], Lp[1:], 'k', lw=0.8, label='pad')
    ax[2].semilogx(f[1:], spec(bass)[1:], color='#e67e22', lw=1.0, label='bass (sidechain)')
    ax[2].set(ylim=(-90, -5), title='Pad and bass spectrum', ylabel='dB')
    fc = keep['bands'][0]
    for (name, s), v in keep['per'].items():
        if s == 1.0:
            ax[3].semilogx(fc, -v, marker='o', ms=3, lw=2.2 if name == new_space_name else 1.0, label=name)
    ax[3].set(title='Space 100: realised pad ducking per third octave', ylabel='dB', xlabel='Hz')
    for q in ax:
        q.set_xlim(45, 10000); q.grid(alpha=0.3, which='both'); q.legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / 'real.png', dpi=100)


def main():
    pad, bass = load('pad'), load('bass')
    lines, keep = [], {}
    smooth_study(pad, lines, keep)
    space_study(pad, bass, lines, keep)
    (OUT / 'real.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    new_s, new_sp = os.environ.get('NEW_SMOOTH', '-1'), os.environ.get('NEW_SPACE', 'fft selfmax 18/12')
    listen(pad, bass, keep, new_s, new_sp)
    plot(pad, bass, keep, new_s, new_sp)


if __name__ == '__main__':
    main()
