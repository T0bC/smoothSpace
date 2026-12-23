"""How much the tracking notches of gen/main.genexpr really cut: six steady tones, 12 dB over pink noise in their sixth octave,
through the real gen~ core (Params at their gen~ defaults) and the numpy model of the pfft~ apply stage (smothe_predict). Gains are
computed from the mix and applied to every tone alone (superposition); cut = tone energy lost from 1 to 3.8 s.
Expected values: the reference study of the notch constants (independent numpy chain, smothe_notch_study.py): mean 4.33 dB at
Smooth 50 %, 6.9 dB at Smooth 100 %."""
import sys

import numpy as np
import pytest

from smothe_gen import ROOT

sys.path.insert(0, str(ROOT / "test" / "live"))
import smothe_predict as sp                                                    # noqa: E402
from smothe_notch_study import SEP, KEEP, FS, scene, tone_cut_db               # noqa: E402


@pytest.fixture(scope="module")
def six_tones():
    return scene('steady', SEP[6])


@pytest.mark.parametrize("smooth,want", [(0.5, 4.3), (1.0, 6.9)])
def test_mean_cut_of_six_tones(six_tones, smooth, want):
    noise, tones, _ = six_tones
    x = noise + sum(tones)
    gains, notch, lo, fr = sp.run_core(x, int(FS), setup=lambda g: g.set_param("smoothAmt", smooth))
    cuts = [tone_cut_db(t[KEEP], sp.apply_model(t, gains, notch, lo, fr)[0][KEEP]) for t in tones]
    assert len(cuts) == 6
    assert abs(float(np.mean(cuts)) - want) < 0.1, cuts
