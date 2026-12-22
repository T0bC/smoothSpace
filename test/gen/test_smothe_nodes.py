"""Node weights of gen/main.genexpr: the shape functions and the per-band weight table built from the node Params.
Expected values: smothe_dsp.node_weights (float64) and the node cases of test/smothe_cases.json."""
import json

import numpy as np
import pytest

from smothe_gen import ROOT, B, K, KIND, make, set_params, run_ticks
from smothe_dsp import Cfg, Node, Params, band_centres, node_weights

CASES = json.loads((ROOT / "test" / "smothe_cases.json").read_text())
FC = band_centres(Cfg())


@pytest.mark.parametrize("kind", ["low", "bell", "high"])
@pytest.mark.parametrize("width", [0.25, 1.0, 3.0])
def test_node_shape_matches_the_prototype_weight_of_one_node(kind, width):
    g = make()
    f = np.geomspace(20.0, 20000.0, 97)
    # amount 1 keeps 1 + shape inside the 0..2 clamp, so the weight minus 1 is the bare shape
    ref = node_weights([Node(True, kind, 700.0, 1.0, width)], f) - 1.0
    got = np.array([g.call("nodeShape", KIND[kind], x, 700.0, width) for x in f])
    assert np.max(np.abs(got - ref)) < 1e-12


@pytest.mark.parametrize("idx", [0, 1, 2])
def test_weight_table_matches_prototype_and_case_table(idx):
    case = CASES["nodes"][idx]
    nodes = [Node(n["on"], n["kind"], n["freq"], n["amount"], n["width"]) for n in case["nodes"]]
    g = make()
    set_params(g, Params(nodes=nodes))
    got = run_ticks(g, np.full((1, B), -40.0))["wnode"][0]
    assert np.max(np.abs(got - node_weights(nodes, FC))) < 1e-12
    assert np.max(np.abs(got - np.array(case["w"]))) < 1e-4        # table is rounded to 4 decimals


def test_default_node_params_are_the_prototype_defaults():
    g = make()
    got = run_ticks(g, np.full((1, B), -40.0))["wnode"][0]
    assert np.max(np.abs(got - node_weights(Params().nodes, FC))) < 1e-12


def test_weights_are_clamped_to_zero_and_two():
    nodes = [Node(True, "bell", 1000.0, 1.0, 1.0), Node(True, "bell", 1000.0, 1.0, 1.0), Node(True, "low", 60.0, -1.0, 1.0),
             Node(True, "low", 60.0, -1.0, 1.0)]
    g = make()
    set_params(g, Params(nodes=nodes))
    got = run_ticks(g, np.full((1, B), -40.0))["wnode"][0]
    assert got.max() == 2.0 and got.min() == 0.0
    assert np.max(np.abs(got - node_weights(nodes, FC))) < 1e-12


def test_weights_are_rebuilt_only_when_a_node_param_changes():
    g = make()
    run_ticks(g, np.full((1, B), -40.0))
    g.data("wnode")[5] = 123.0                         # marker: an untouched table keeps it
    g.run([], n=K)
    assert g.data("wnode")[5] == 123.0
    g.set_param("n3Amt", -0.5)
    g.set_param("n3On", 1)
    g.run([], n=K)
    nodes = [Params().nodes[0], Node(True, "bell", 800.0, -0.5, 1.0), Params().nodes[1]]
    assert np.max(np.abs(np.array(g.data("wnode")) - node_weights(nodes, FC))) < 1e-12
