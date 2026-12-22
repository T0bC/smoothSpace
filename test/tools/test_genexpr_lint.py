"""Tests of the compile-rule lint of tools/genexpr_run.py: gen~ in Live fails with "variable peek_NNNN is not defined" when a
peek() sits inside the argument of a user function, or when a user-function call shares an expression with a peek().
The runner (--check) must reject both and accept the safe form (peek read into a variable, function called in its own statement)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from genexpr_run import GenProgram, GenError  # noqa: E402

HEAD = "f(a, b) {\n    return a + b;\n}\nData d(4);\n"


def compile_src(body):
    """Compile a program with a user function f and a Data d, followed by `body`."""
    return GenProgram.from_source(HEAD + body)


def test_peek_directly_in_a_user_function_argument_is_rejected():
    with pytest.raises(GenError, match="peek.*argument of f"):
        compile_src("out1 = f(peek(d, 1), in1);\n")


def test_peek_nested_deeper_in_a_user_function_argument_is_rejected():
    with pytest.raises(GenError, match="peek.*argument of f"):
        compile_src("out1 = f(in1, max(peek(d, 2), 0) * 2);\n")


def test_user_call_and_peek_in_the_same_assignment_are_rejected():
    with pytest.raises(GenError, match="same expression"):
        compile_src("out1 = f(in1, in2) + peek(d, 0);\n")


def test_user_call_and_peek_in_the_same_if_condition_are_rejected():
    with pytest.raises(GenError, match="same expression"):
        compile_src("if (peek(d, 0) > f(in1, in2)) {\n    out1 = 1;\n}\n")


def test_peek_read_into_a_variable_before_the_call_is_accepted_and_runs():
    g = compile_src("v = peek(d, 1);\nout1 = f(v, in1);\n")
    g.data("d")[1] = 0.25
    assert g.run([[0.5]])[0] == [0.75]


def test_peek_and_user_call_in_separate_statements_are_accepted_and_run():
    g = compile_src("out1 = f(in1, in2);\nout2 = peek(d, 3) + 1;\n")
    g.data("d")[3] = 2.0
    assert g.run([[1.0], [2.0]]) == [[3.0], [3.0]]


def test_peek_without_a_user_call_in_one_expression_is_accepted():
    g = compile_src("out1 = max(peek(d, 0), 0.5) * in1;\n")
    g.data("d")[0] = 2.0
    assert g.run([[3.0]])[0] == [6.0]


# gen~ in Live resolves a function argument named like a built-in constant (e, pi, ...) to the constant, not to the argument
# (measured: kneeDb(e, thr) returned e^2 / 6 = 1.2315 for every input), so the runner must reject such names.
def test_function_argument_named_e_is_rejected():
    with pytest.raises(GenError, match="argument 'e'.*constant"):
        GenProgram.from_source("g(e, t) {\n    return e - t;\n}\nout1 = g(in1, 1);\n")


def test_function_argument_named_pi_is_rejected():
    with pytest.raises(GenError, match="argument 'pi'.*constant"):
        GenProgram.from_source("g(pi) {\n    return pi * 2;\n}\nout1 = g(in1);\n")


def test_function_argument_with_a_plain_name_returns_the_argument_value():
    g = GenProgram.from_source("g(ov, t) {\n    return ov - t;\n}\nout1 = g(in1, 1);\n")
    assert g.run([[5.0, -2.5]])[0] == [4.0, -3.5]
