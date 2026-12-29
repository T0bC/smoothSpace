"""Node-weight cases for the JS mirror of the weight curve: values produced by RUNNING the shipped gen~ code.

`build()` returns {"shape": [...], "freqs": [...], "weights": [...]}: nodeShape() calls, and the weight table of
gen/fft_engine.genexpr (clamp(1 + sum amount * shape, 0, 2), one value per FFT bin) read at logarithmically spaced
bins with their frequencies. Run this file to rewrite test/nodes_cases.json; test_node_cases.py fails when the file no
longer matches the gen~ code."""
import json

import numpy as np

from fft_engine_gen import N, ROOT, Engine

OUT = ROOT / "test" / "nodes_cases.json"
SR = 48000
BIN_SET = np.unique(np.round(np.geomspace(1, N // 2, 80)).astype(int))     # bin 0 (0 Hz) has no place on a log axis
SETS = [
    [[1, 0, 60, -1, 1], [1, 2, 16000, -1, 1]],
    [[1, 1, 1000, -0.5, 1], [1, 1, 1000, 1, 0.5], [1, 2, 8000, 0.7, 2]],
    [[1, 1, 1000, 1, 1], [1, 1, 1000, 1, 1], [1, 0, 60, -1, 1], [1, 0, 60, -1, 1]],
    [[0, 0, 60, -1, 1], [1, 1, 1180, 0.6, 1], [1, 1, 3900, -0.8, 0.7], [1, 2, 12000, -0.5, 1.5], [0, 1, 500, 1, 4]],
]


def build():
    """All cases from the gen~ file: nodes are [on, type, freq, amount, width]."""
    g = Engine(SR).g
    shape = []
    for kind in (0, 1, 2):
        for width in (0.25, 1.0, 3.0):
            for f in np.geomspace(20.0, 20000.0, 31):
                shape.append([kind, float(f), 700.0, width, g.call("nodeShape", kind, float(f), 700.0, width)])
    silence = np.zeros(N, complex)
    weights = []
    for nodes in SETS:
        e = Engine(SR)
        for n in range(6):
            on, typ, freq, amt, width = nodes[n] if n < len(nodes) else [0, 1, 1000, 0, 1]
            for key, v in (("On", on), ("Type", typ), ("Freq", freq), ("Amt", amt), ("Width", width)):
                e.set(**{f"n{n + 1}{key}": v})
        e.frame(silence, silence, silence)                                  # the table is built over one frame
        table = e.g.data("wnode")
        weights.append({"nodes": nodes, "w": [float(table[k]) for k in BIN_SET]})
    return {"shape": shape, "freqs": [float(k) * SR / N for k in BIN_SET], "weights": weights}


if __name__ == "__main__":
    OUT.write_text(json.dumps(build()) + "\n")
