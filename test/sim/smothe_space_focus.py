"""Explainer page for the Space Focus control: two pictures and an A/B player, per sidechain (real bass, synthesised lead).

Why: show a producer what Focus 100 % against 0 % ducks, using the same Python model as the studies (smothe_real).
Run (from smotheSpace/): conda run -n m4l-dev python test/sim/smothe_space_focus.py
Reads "smotheSpace_test Project/Samples/test_material/" (read only), writes test/sim/out/space_focus/
(index.html, *.mp4 = AAC audio via afconvert, the source WAVs in wav/) and prints the numbers used on the page.
"""
import subprocess
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter

import smothe_bincurve as bc
import smothe_real as sr

FS = 48000.0
END = int(16 * FS)
DF = FS / bc.N
ROOT = Path(__file__).resolve().parents[2]
MAT = ROOT.parent / 'smotheSpace_test Project' / 'Samples' / 'test_material'
OUT = Path(__file__).parent / 'out' / 'space_focus'
MAX_CUT = 12.0
FMIN, FMAX = 40.0, 10000.0
W, X0, X1 = 420, 8, 412                                              # panel width and plot edges in SVG units


def thresholds(focus):
    """Focus 0..1 -> (zero_db, full_db) under the sidechain's loudest level."""
    return 18.0 + 30.0 * (1 - focus), 12.0 + 12.0 * (1 - focus)


def duck_cut(sc, main, focus):
    """Cut in dB per (frame, bin) at Space 100 %, Width 0 %, Max Cut 12 dB, attack 10 ms, release 100 ms."""
    zero, full = thresholds(focus)
    return sr.space_bins(sc, main, 1.0, MAX_CUT, zero, full, 10.0, 100.0, width_oct=0.0)


def ducked_ranges(cut, min_db=6.0, lo=FMIN, hi=FMAX):
    """One frame of cut per bin -> [(first Hz, last Hz)] of the runs cut by at least min_db inside lo..hi."""
    f = np.arange(len(cut)) * DF
    on = (cut >= min_db - 1e-9) & (f >= lo) & (f <= hi)
    edge = np.flatnonzero(np.diff(np.r_[False, on, False].astype(int)))
    return [(float(f[a]), float(f[b - 1])) for a, b in zip(edge[::2], edge[1::2])]


def _vertex(L, k):
    """Parabolic peak position (in bins) around bin k of the dB spectrum L."""
    a, b, c = L[k - 1], L[k], L[k + 1]
    d = a - 2 * b + c
    return k + (0.5 * (a - c) / d if d < 0 else 0.0)


def peak_hz(sc, frame):
    """Frequency of the sidechain's loudest bin in one analysis frame."""
    L = bc.spectrum_levels(sc)[frame]
    k = int(np.clip(np.argmax(L), 1, len(L) - 2))
    return float(_vertex(L, k) * DF)


def matched(sigs):
    """All versions at the loudness of 'dry' (one common gain on top if a peak would clip)."""
    return sr.level_match(sigs, 'dry')


def melody_notes(pad, count=5, lo=261.6, hi=523.3):
    """The pad's strongest long-term partials between C4 and C5, Hz, strongest first."""
    n = 16384
    fr = np.lib.stride_tricks.sliding_window_view(pad.mean(1), n)[::n // 4] * np.hanning(n)
    L = 10 * np.log10((np.abs(np.fft.rfft(fr)) ** 2).mean(0) + 1e-20)
    pk = [k for k in range(8, len(L) - 8) if L[k] == L[k - 6:k + 7].max() and lo <= k * FS / n <= hi]
    pk.sort(key=lambda k: -L[k])
    return [float(_vertex(L, k) * FS / n) for k in pk[:count]]


def lead(notes, n):
    """Mono lead: band-limited saw (additive) through a closing lowpass, notes with gaps, on a 120 bpm grid."""
    beat = 0.5
    # (start beat, length in beats, note index) over two bars
    bar2 = [(0.0, 0.75, 0), (1.0, 0.75, 1), (2.5, 1.0, 2), (4.0, 1.5, 3), (6.0, 0.5, 1), (7.0, 0.75, 4)]
    x = np.zeros(n)
    for rep in range(int(np.ceil(n / (8 * beat * FS)))):
        for start, length, i in bar2:
            a = int((rep * 8 + start) * beat * FS)
            m = min(int((length * beat + 0.08) * FS), n - a)
            if m <= 0:
                continue
            t = np.arange(m) / FS
            f0 = notes[i % len(notes)]
            env = np.minimum(t / 0.01, 1) * np.clip((length * beat + 0.08 - t) / 0.08, 0, 1)
            fc = 900 + 3000 * np.exp(-t / 0.25)
            v = sum(np.sin(2 * np.pi * h * f0 * t) / h / np.sqrt(1 + (h * f0 / fc) ** 4)
                    for h in range(1, int(10000 / f0) + 1))
            x[a:a + m] += v * env
    return x


def load(name):
    fs, x = wavfile.read(MAT / (name + '_dry_120bpm_bar20.wav'))
    assert fs == FS
    return x[:END + bc.LAT].astype(float) / 2 ** 31


def frame_time(k):
    """Centre of analysis frame k in seconds."""
    return ((k + 1) * bc.HOP - bc.N / 2) / FS


def pick_moment(Lsc, Lpad, cuts):
    """A typical settled note: loudest sidechain bin unchanged for 0.25 s, both signals sounding; of those frames the one
    with the median difference in ducked width (octaves) between Focus 0 and 100 %."""
    k_max, lv = Lsc.argmax(1), Lsc.max(1)
    pad = 10 * np.log10(np.sum(10 ** (Lpad / 10), 1))
    f = np.arange(1025) * DF
    oct_ = np.where((f >= FMIN) & (f <= FMAX), 1 / np.maximum(f, DF), 0)
    good = [k for k in range(int(2 * FS / bc.HOP), int(15.5 * FS / bc.HOP))
            if np.ptp(k_max[k - 24:k + 5]) <= 1 and lv[k] > np.percentile(lv, 90) - 6 and pad[k] > np.median(pad) - 3]
    width = [((cuts[0.0][k] >= 6) * oct_).sum() - ((cuts[1.0][k] >= 6) * oct_).sum() for k in good]
    return good[int(np.argsort(width)[len(width) // 2])]


# ---------------------------------------------------------------- drawing

def fx(f):
    return X0 + (X1 - X0) * np.log(f / FMIN) / np.log(FMAX / FMIN)


EDGE = np.geomspace(FMIN, FMAX, 341)
MID = np.sqrt(EDGE[1:] * EDGE[:-1])


def per_column(v):
    """Bin values -> one value per plot column: maximum of the bins inside, else interpolated."""
    f = np.arange(len(v)) * DF
    out = np.interp(MID, f, v)
    for i in range(len(MID)):
        inside = v[(f >= EDGE[i]) & (f < EDGE[i + 1])]
        if len(inside):
            out[i] = max(out[i], inside.max())
    return out


def sidechain_curve(L):
    """Sidechain levels per bin (what the rule compares at Width 0 %) -> one value per plot column."""
    return per_column(L)


def path(v, top, bottom, y0, y1, close=False):
    """Column values in dB (top..bottom) -> SVG path between y0 and y1."""
    y = y0 + (top - np.clip(v, bottom, top)) / (top - bottom) * (y1 - y0)
    d = 'M' + ' L'.join('%.1f %.1f' % (fx(f), q) for f, q in zip(MID, y))
    return d + (' L%.1f %.1f L%.1f %.1f Z' % (fx(MID[-1]), y1, fx(MID[0]), y1) if close else '')


def hz(f):
    if f >= 1000:
        return '%.1f kHz' % (f / 1000)
    return '%d Hz' % (round(f / 10) * 10 if f >= 100 else round(f))


def ranges_text(rs):
    if len(rs) > 4:
        return '%d separate areas between %s and %s' % (len(rs), hz(rs[0][0]), hz(rs[-1][1]))
    out = []
    for lo, hi in rs:
        out.append(hz(lo) if hz(lo) == hz(hi) else '%s to %s' % (hz(lo), hz(hi)))
    return ', '.join(out) or 'nothing'


def label_side(col, low_db):
    """'left' or 'right': the end of the plot where fewer curve columns reach up to low_db, the lower edge of a level
    label (right when both are equal)."""
    span = 165 / (X1 - X0)                                           # widest label as a part of the plot
    n = int(len(col) * span)
    return 'left' if np.sum(col[:n] > low_db) < np.sum(col[-n:] > low_db) else 'right'


def panel(env, Lpad, cut, f_peak, focus, name, pad_top, side_top):
    """One SVG: sidechain with the two level lines on top, pad before / after below, same frequency axis."""
    zero, full = thresholds(focus)
    peak = env['max']
    top, bot = side_top, side_top - 70
    a0, a1, b0, b1 = 40, 240, 290, 430

    def ya(db):
        return a0 + (top - db) / (top - bot) * (a1 - a0)

    s = ['<svg viewBox="0 0 %d 458" role="img" aria-label="Focus %d %%: %s spectrum and pad spectrum at one moment">'
         % (W, focus * 100, name)]
    col = np.interp(MID, np.arange(1025) * DF, cut)
    for i in range(len(MID)):
        if col[i] > 0.4:
            for y0, y1 in ((a0, a1), (b0, b1)):
                s.append('<rect class="shade" x="%.2f" y="%d" width="%.2f" height="%d" fill-opacity="%.2f"/>'
                         % (fx(EDGE[i]), y0, fx(EDGE[i + 1]) - fx(EDGE[i]), y1 - y0, 0.34 * col[i] / MAX_CUT))
    for f in (50, 100, 200, 500, 1000, 2000, 5000, 10000):
        for y0, y1 in ((a0, a1), (b0, b1)):
            s.append('<line class="grid" x1="%.1f" x2="%.1f" y1="%d" y2="%d"/>' % (fx(f), fx(f), y0, y1))
        s.append('<text class="tick" x="%.1f" y="450" text-anchor="%s">%s</text>'
                 % (fx(f), 'end' if f == 10000 else 'middle', '%dk' % (f // 1000) if f >= 1000 else f))
    s.append('<text class="head" x="%d" y="16">%s (the sidechain)</text>' % (X0, name.capitalize()))
    s.append('<path class="sc" d="%s"/>' % path(env['col'], top, bot, a0, a1, True))
    for db, label, dy in ((peak - full, 'ducks fully above here', -6), (peak - zero, 'never ducks below here', 16)):
        s.append('<line class="level" x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (X0, X1, ya(db), ya(db)))
        low = top - (ya(db) + dy + 3 - a0) / (a1 - a0) * (top - bot)
        side = label_side(env['col'], low)
        s.append('<text class="lab" x="%d" y="%.1f" text-anchor="%s">%s</text>'
                 % ((X0, ya(db) + dy, 'start', label) if side == 'left' else (X1, ya(db) + dy, 'end', label)))
    px, py = fx(max(f_peak, FMIN)), ya(peak)
    left = px < W * 0.6
    s.append('<circle class="dot" cx="%.1f" cy="%.1f" r="5"/>' % (px, py))
    s.append('<text class="lab strong" x="%.1f" y="%.1f" text-anchor="%s">loudest: %s</text>'
             % (px + (9 if left else -9), py - 5, 'start' if left else 'end', hz(f_peak)))
    s.append('<text class="head" x="%d" y="%d">Pad: before (line), after (filled)</text>' % (X0, b0 - 24))
    for lo, hi in ducked_ranges(cut):
        s.append('<rect class="bar" x="%.1f" y="%d" width="%.1f" height="7" rx="2"/>'
                 % (fx(lo), b0 - 12, max(fx(hi) - fx(lo), 3)))
    s.append('<path class="after" d="%s"/>' % path(per_column(Lpad - cut), pad_top, pad_top - 48, b0, b1, True))
    s.append('<path class="before" d="%s"/>' % path(per_column(Lpad), pad_top, pad_top - 48, b0, b1))
    for y in (a1, b1):
        s.append('<line class="axis" x1="%d" x2="%d" y1="%d" y2="%d"/>' % (X0, X1, y, y))
    s.append('</svg>')
    return ''.join(s)


# ---------------------------------------------------------------- page

def encode(name, x, out=OUT):
    """Stereo x -> out/wav/name.wav and out/name.mp4 (AAC in an MP4 container)."""
    wav = out / 'wav' / (name + '.wav')
    sr.write_wav24(wav, x)
    subprocess.run(['afconvert', '-f', 'mp4f', '-d', 'aac', '-b', '160000', str(wav), str(out / (name + '.mp4'))],
                   check=True)


def case(key, name, pad, sc):
    """Model, pictures, audio and numbers for one sidechain -> (dict of page pieces, printed numbers)."""
    cuts = {f: duck_cut(sc, pad, f) for f in (1.0, 0.0)}
    Lsc, Lpad = bc.spectrum_levels(sc), bc.spectrum_levels(pad)
    k = pick_moment(Lsc, Lpad, cuts)
    fp = peak_hz(sc, k)
    env = dict(max=float(Lsc[k].max()), col=sidechain_curve(Lsc[k]))
    dry = pad[:END]
    ducked = {'f%d' % (f * 100): bc.apply_gains(pad, cuts[f])[bc.LAT:END + bc.LAT] for f in cuts}
    loud = {v: sr.loudness(y) - sr.loudness(dry) for v, y in ducked.items()}
    sets = dict(mix=matched({'dry': dry + sc[:END], **{v: y + sc[:END] for v, y in ducked.items()}}),
                solo=matched({'dry': dry, **ducked}))
    for kind, d in sets.items():
        for v, x in d.items():
            encode('%s_%s_%s' % (key, kind, v), x)
    pad_top = float(Lpad[k].max()) + 3
    figs, nums = [], ['%s: moment %.2f s (frame %d), loudest %.1f Hz' % (name, frame_time(k), k, fp)]
    for f in (1.0, 0.0):
        v = 'f%d' % (f * 100)
        rs = ducked_ranges(cuts[f][k])
        cap = 'Cut by 6 dB or more at this moment: <b>%s</b>. Over the whole loop the pad gets <b>%.1f dB quieter</b>.' % (
            ranges_text(rs), -loud[v])
        figs.append('<figure><h3>Focus %d %%</h3>%s<figcaption>%s</figcaption></figure>'
                    % (f * 100, panel(env, Lpad[k], cuts[f][k], fp, f, name, pad_top, env['max'] + 10), cap))
        nums.append('  Focus %d: ranges %s | pad loudness %.2f dB' % (f * 100, ranges_text(rs), loud[v]))
    return dict(figs=''.join(figs), time='%.1f' % frame_time(k), loud=(loud['f0'], loud['f100'])), nums


def player(key, label):
    return '''<div class="player" data-case="%s">
<button type="button" class="play" id="%s-play">Play</button>
<div class="seg" role="group" aria-label="%s version">
<button type="button" data-v="dry" id="%s-dry" aria-pressed="true">No ducking</button>
<button type="button" data-v="f100" id="%s-f100" aria-pressed="false">Focus 100 %%</button>
<button type="button" data-v="f0" id="%s-f0" aria-pressed="false">Focus 0 %%</button>
</div>
<label><input type="checkbox" id="%s-solo"> pad alone</label>
<progress max="16" value="0" aria-label="Position in the loop"></progress>
<p class="status" aria-live="polite">The three versions are matched in loudness, both with and without the %s.</p>
</div>''' % (key, key, label, key, key, key, key, label)


def build(pieces):
    html = (Path(__file__).parent / 'smothe_space_focus.html').read_text()
    for k, v in pieces.items():
        html = html.replace('{{%s}}' % k, v)
    (OUT / 'index.html').write_text(html)


def main():
    (OUT / 'wav').mkdir(parents=True, exist_ok=True)
    pad, bass = load('pad'), load('bass')
    notes = melody_notes(pad[:END])
    mono = lead(notes, len(pad))
    syn = np.stack([mono, mono], 1)
    syn *= 10 ** ((sr.loudness(pad[:END]) - sr.loudness(syn[:END])) / 20)
    pieces, louds = {}, {}
    print('lead notes: ' + ', '.join('%.0f' % f for f in notes))
    for key, name, sc, label in (('bass', 'bass', bass, 'bass'), ('lead', 'lead', syn, 'lead')):
        d, nums = case(key, name, pad, sc)
        louds[key] = d['loud']
        print('\n'.join(nums))
        pieces.update({key + '_figs': d['figs'], key + '_time': d['time'], key + '_player': player(key, label)})
    pieces['rule_high'] = ('<b>High Focus (near 100 %)</b> when the pad should keep most of itself: '
                           'it makes room only where the other instrument is strongest.')
    pieces['rule_low'] = ('<b>Low Focus (near 0 %%)</b> when the overtones need room too. The pad then gets quieter overall: '
                          'here %.0f dB against %.0f dB with the bass, %.0f dB against %.0f dB with the lead.'
                          % tuple(-x for x in (*louds['bass'], *louds['lead'])))
    build(pieces)


if __name__ == '__main__':
    main()
