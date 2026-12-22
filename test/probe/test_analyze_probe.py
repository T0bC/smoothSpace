"""TEMP probe analyzer (test/probe/analyze_probe.py): a synthetic recording built by an INDEPENDENT numpy model of pfft~ overlap-add
(a frame every 512 samples on a chosen grid phase, a frame reads the probe buffer `r_true` samples after its first input sample, Hann
synthesis window, bin-64 cosine, output delayed by `lat`) must give back an r window of 64 samples that contains r_true.
Closed form of the expectation: the pulses start at M_j = m0 + 4160 j, a frame starting at s reads the pulse when s + r_true - M is in
[0, 64), so the analyzer sees r = M - s = r_true - delta with delta = (g + r_true - m0) mod 64 and reports [r_true - delta, +64)."""
import struct
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_probe import analyze, main, read_wav  # noqa: E402

N, HOP, LAT, P, W, BIN = 2048, 512, 1984, 4160, 64, 64


def synth(g, r_true, m0=0, periods=40, amp=0.01):
    """Stereo (L = bursts, R = markers) of the probe: frames start at g + 512 k and emit a Hann-windowed bin-64 cosine
    (starting at s + lat) when the pulse (1 on [M_j, M_j + 64) with M_j = m0 + 4160 j) is under their read time s + r_true."""
    n = m0 + periods * P + N + LAT + 4000
    left, right = np.zeros(n), np.zeros(n)
    for j in range(periods):
        right[m0 + j * P] = 1.0
    win = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
    burst = amp * win * np.cos(2 * np.pi * BIN * np.arange(N) / N)
    s = g
    while s + LAT + N <= n:
        t = s + r_true - m0
        if t >= 0 and (t % P) < W and t // P < periods:
            left[s + LAT: s + LAT + N] += burst
        s += HOP
    return left, right


@pytest.mark.parametrize("g, r_true, m0", [(0, 1920, 0), (192, 1984, 128), (100, 1950, 64), (448, 1850, 0)])
def test_recovers_the_r_window_that_contains_the_true_read_offset(g, r_true, m0):
    left, right = synth(g, r_true, m0)
    res = analyze(left, right, n=N, lat=LAT)
    delta = (g + r_true - m0) % W
    assert res["r_window"] == (r_true - delta, r_true - delta + W)
    assert res["r_window"][0] <= r_true < res["r_window"][1]
    assert len(res["markers"]) == 40
    assert len(res["hits"]) in (4, 5)                                # one frame per 8 periods sees a pulse (a frame cannot start before 0)
    assert len(res["misses"]) == 40 - len(res["hits"])
    assert {h["r"] for h in res["hits"]} == {r_true - delta}


def test_burst_grid_phase_and_marker_positions_are_reported():
    g, r_true, m0 = 192, 1984, 128
    left, right = synth(g, r_true, m0)
    res = analyze(left, right, n=N, lat=LAT)
    assert res["grid_phase"] == g % HOP
    assert res["markers"][:3] == [m0, m0 + P, m0 + 2 * P]
    hit = res["hits"][0]
    j = (hit["marker"] - m0) // P                                     # M_j = m0 + 4160 j = m0 + 64 j (mod 512)
    assert hit["pos"] == (m0 + 64 * j - g) % HOP
    assert hit["r"] == 1984 - (g + 1984 - m0) % W


def test_a_recording_without_bursts_gives_all_markers_as_misses():
    left, right = synth(0, 1920, 0)
    res = analyze(np.zeros_like(left), right, n=N, lat=LAT)
    assert res["hits"] == [] and res["r_window"] is None and len(res["misses"]) == 40


def _write_float_wav(path, data, sr):
    """Minimal IEEE-float32 stereo WAV writer (format tag 3), independent of the reader under test."""
    raw = data.astype("<f4").tobytes()
    hdr = b"fmt " + struct.pack("<IHHIIHH", 16, 3, 2, sr, sr * 8, 8, 32)
    path.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(hdr) + 8 + len(raw)) + b"WAVE" + hdr + b"data" + struct.pack("<I", len(raw)) + raw)


def test_command_line_on_a_float_wav_and_a_16_bit_wav(tmp_path, capsys):
    left, right = synth(192, 1984, 128, periods=24, amp=0.4)
    stereo = np.stack([left, right], axis=1)
    fpath = tmp_path / "f.wav"
    _write_float_wav(fpath, stereo, 48000)
    ipath = tmp_path / "i.wav"
    with wave.open(str(ipath), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes((np.round(stereo * 32767)).astype("<i2").tobytes())
    data, sr = read_wav(fpath)
    assert sr == 48000 and data.shape == stereo.shape and np.abs(data - stereo).max() < 1e-7
    data16, sr16 = read_wav(ipath)
    assert sr16 == 44100 and np.abs(data16 - stereo).max() < 1e-4
    delta = (192 + 1984 - 128) % W
    for path in (fpath, ipath):
        assert main([str(path)]) == 0
        out = capsys.readouterr().out
        assert "r window: [%d, %d)" % (1984 - delta, 1984 - delta + W) in out
