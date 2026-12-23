"""
test_gen_loops.py -- loop rule for the shipped gen~ code (each entry file with every include expanded, as the pack writes it).

What: the packed codebox contains no `while` / `do` loop; every loop is a `for` with a counter.
Why:  in Live (Max 9, Live 12.4.17) the insertion-sort `while` of the notch pick never ended in gen~ although it ends after
      at most 5 steps in the offline runner: gen~ aborted ("Too many iterations (runaway loop?)") and the device went
      silent. `for` loops run correctly in Live; the runner cannot reproduce the difference, so the rule is checked on
      the source.
"""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from amxd import expand_genexpr  # noqa: E402

LOOP_WORD = re.compile(r"\b(while|do)\s*[({]")


@pytest.mark.parametrize("src", ["gen/fft_engine.genexpr", "gen/io.genexpr", "gen/main.genexpr"])
def test_the_packed_gen_code_has_no_while_or_do_loop(src):
    code = expand_genexpr(src)
    found = [(n, line.split("//")[0].strip()) for n, line in enumerate(code.split("\n"), 1)
             if LOOP_WORD.search(line.split("//")[0])]
    assert found == []
