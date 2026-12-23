"""Node-weight cases for the JS mirror of the weight curve: values produced by RUNNING the shipped gen~ code.

`build()` returns {"shape": [...], "weights": [...]}: nodeShape() calls and the per-band weight table of gen/main.genexpr
(clamp(1 + sum amount * shape, 0, 2)). Run this file to rewrite test/nodes_cases.json; test_node_cases.py fails when the
file no longer matches the gen~ code."""
import json

import numpy as np

from smothe_gen import ROOT, B, make, run_ticks

OUT = ROOT / "test" / "nodes_cases.json"
SETS = [
    [[1, 0, 60, -1, 1], [1, 2, 16000, -1, 1]],
    [[1, 1, 1000, -0.5, 1], [1, 1, 1000, 1, 0.5], [1, 2, 8000, 0.7, 2]],
    [[1, 1, 1000, 1, 1], [1, 1, 1000, 1, 1], [1, 0, 60, -1, 1], [1, 0, 60, -1, 1]],
    [[0, 0, 60, -1, 1], [1, 1, 1180, 0.6, 1], [1, 1, 3900, -0.8, 0.7], [1, 2, 12000, -0.5, 1.5], [0, 1, 500, 1, 4]],
]


def build():
    """All cases from the gen~ file: nodes are [on, type, freq, amount, width]."""
    g = make()
    shape = []
    for kind in (0, 1, 2):
        for width in (0.25, 1.0, 3.0):
            for f in np.geomspace(20.0, 20000.0, 31):
                shape.append([kind, float(f), 700.0, width, g.call("nodeShape", kind, float(f), 700.0, width)])
    weights = []
    for nodes in SETS:
        g = make()
        for n in range(6):
            on, typ, freq, amt, width = nodes[n] if n < len(nodes) else [0, 1, 1000, 0, 1]
            for key, v in (("On", on), ("Type", typ), ("Freq", freq), ("Amt", amt), ("Width", width)):
                g.set_param(f"n{n + 1}{key}", v)
        w = run_ticks(g, np.full((1, B), -40.0))["wnode"][0]
        weights.append({"nodes": nodes, "w": [float(x) for x in w]})
    return {"shape": shape, "weights": weights}


if __name__ == "__main__":
    OUT.write_text(json.dumps(build()) + "\n")
