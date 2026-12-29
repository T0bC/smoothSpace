"""test/nodes_cases.json (input of the JS weight-curve test) still matches what the shipped gen~ code computes."""
import json

import numpy as np

from node_cases import OUT, build


def test_case_file_matches_the_gen_code():
    stored, fresh = json.loads(OUT.read_text()), build()
    assert np.allclose([c for c in stored["shape"]], fresh["shape"], rtol=0, atol=1e-12)
    assert stored["freqs"] == fresh["freqs"]
    assert len(stored["weights"]) == len(fresh["weights"])
    for a, b in zip(stored["weights"], fresh["weights"]):
        assert a["nodes"] == b["nodes"]
        assert np.allclose(a["w"], b["w"], rtol=0, atol=1e-12)
